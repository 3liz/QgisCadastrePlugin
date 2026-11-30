""" Carte d'identité de la parcelle: data, masks of the sensitive data and PDF """

import re

from pathlib import Path

from qgis.core import (
    QgsAbstractDatabaseProviderConnection,
    QgsLayoutExporter,
    QgsLayoutFrame,
    QgsLayoutItemManualTable,
    QgsLayoutMultiFrame,
    QgsLayoutSize,
    QgsLayoutTable,
    QgsProject,
    QgsTableCell,
    QgsUnitTypes,
    QgsVectorLayer,
)

import cadastre.cadastre_common_base as common_utils

from cadastre.cadastre_common_base import SensitiveData
from cadastre.carte_identite import (
    CELL_MARGIN,
    CONTENT_SIZE,
    LOCAUX,
    CarteIdentite,
    PageWriter,
    PROPRIETAIRES,
    column_width,
    build_layouts,
    export_carte_identite,
    export_layouts,
    load_carte_identite,
    section_values,
    text_context,
)
from cadastre.fiche import DisplayOptions
from cadastre.releve_layout import GRID_STROKE, text_format

from .test_majic_data import COPROPRIETE, database, parcelles  # noqa: F401


def connection(layer: QgsVectorLayer) -> tuple[QgsAbstractDatabaseProviderConnection, dict[str, str]]:
    """ The connection to the test database and its parameters, from the layer of the parcelles """
    params = common_utils.getConnectionParameterFromDbLayer(layer)
    connector = common_utils.getConnectorFromUri(params)
    assert connector is not None
    return connector, params


def column(fields: list, rows: list[list[str]], name: str) -> list[str]:
    """ The values of a column of the rows of a section """
    index = [f.name for f in fields].index(name)
    return [row[index] for row in rows]


def test_load(parcelles: QgsVectorLayer):  # noqa: F811
    """ The parcel, its owners and one row per local, with its lot and its share in the copropriété """
    carte = load_carte_identite(*connection(parcelles), COPROPRIETE)
    assert carte is not None
    assert carte.values["code"].strip() == "A0107"
    assert carte.values["annee"]
    assert carte.proprietaires
    assert len(carte.locaux) == 5
    assert all(
        local["nom_adresse_invariant_cle"] and local["local10"] for local in carte.locaux
    )


def test_owners(parcelles: QgsVectorLayer):  # noqa: F811
    """ A local with several owners has one row, with all its owners """
    carte = load_carte_identite(*connection(parcelles), COPROPRIETE)
    assert carte is not None
    # Lot 1 belongs to M and MME CHABAUD
    rows = [local for local in carte.locaux if local["lots"] == "Lot 1 : 2400/10000"]
    assert len(rows) == 1
    text = rows[0]["nom_adresse_invariant_cle"]
    assert "M CHABAUD/GILLES" in text
    # Her usage name, then her birth name
    assert "MME CHABAUD/MONIQUE, née ROUVIERE/MONIQUE" in text
    # The invariant and its key are on the last line
    assert text.splitlines()[-1] == f"{rows[0]['invariant']} {rows[0]['cle']}"
    # Démembrement, nature and occupation on 3 lines, each value written once
    assert len(rows[0]["demembrement_nature_occupation"].splitlines()) == 3

    # assert load_carte_identite(*connection(parcelles), "1320290000Z9999") is None


def test_masks(parcelles: QgsVectorLayer):  # noqa: F811
    """ The sensitive data are masked without the right, like in the fiche parcellaire """
    carte = load_carte_identite(*connection(parcelles), COPROPRIETE)
    assert carte is not None

    fields, rows = section_values(PROPRIETAIRES, carte.proprietaires, DisplayOptions())
    assert set(column(fields, rows, "date_naissance")) <= {"XX/XX/XXXX", ""}
    fields, rows = section_values(LOCAUX, carte.locaux, DisplayOptions())
    # assert set(column(fields, rows, "valeur_locative")) <= {"XXX", ""}
    # assert set(column(fields, rows, "exonerations")) <= {"XXX", ""}

    options = DisplayOptions(sensitive=SensitiveData.full())
    fields, rows = section_values(PROPRIETAIRES, carte.proprietaires, options)
    assert "XX/XX/XXXX" not in column(fields, rows, "date_naissance")
    fields, rows = section_values(LOCAUX, carte.locaux, options)
    # assert "XXX" not in column(fields, rows, "valeur_locative")
    # assert any(column(fields, rows, "valeur_locative"))


def test_pdf(parcelles: QgsVectorLayer, tmp_path: Path, output_dir: Path):  # noqa: F811
    """ The PDF of the carte d'identité, and an image of its first page to look at """
    path = export_carte_identite(
        QgsProject.instance(), *connection(parcelles), COPROPRIETE, tmp_path, SensitiveData.full()
    )
    assert path is not None
    assert path.read_bytes().startswith(b"%PDF")

    carte = load_carte_identite(*connection(parcelles), COPROPRIETE)
    assert carte is not None
    layouts = build_layouts(QgsProject.instance(), carte, SensitiveData())
    assert len(layouts) == 1
    layout = layouts[0]
    image = output_dir / "carte_identite.png"
    settings = QgsLayoutExporter.ImageExportSettings()
    settings.dpi = 100
    assert QgsLayoutExporter(layout).exportToImage(str(image), settings) == QgsLayoutExporter.ExportResult.Success


def test_pages(output_dir: Path):
    """ A long table continues on the next pages, and the page numbers are written """
    locaux = [
        {
            "nom_adresse_invariant_cle": f"M DUPONT/JEAN, MME DUPONT/MARIE, SCI DES OLIVIERS DU MIDI ET DE PROVENCE 02900{i:05d}",
            "demembrement_nature_occupation": "Appartement",
            "lots": "1990  10/1000",
            "surface": "75", "categorie": "5",
            "batiment": "A", "entree": "01", "niveau": "02", "porte": f"{i:05d}",
        }
        for i in range(80)
    ]
    carte = CarteIdentite(
        "1320290000A0001",
        {
            "code": "A0001",
            "commune": "TEST",
            "adresse": "10 RUE MACHIN",
            "contenance": "100",
            "pourcentage_bati": "15",
        },
        [],
        locaux
    )
    layouts = build_layouts(QgsProject.instance(), carte, SensitiveData.full())
    assert len(layouts) > 2
    assert all(layout.pageCollection().pageCount() == 1 for layout in layouts)
    # One page of the PDF per layout
    pdf = output_dir / "carte_identite_pages.pdf"
    assert export_layouts(layouts, pdf, "Test")
    assert len(re.findall(rb"/Type\s*/Page[^s]", pdf.read_bytes())) == len(layouts)
    layout = layouts[0]
    image = output_dir / "carte_identite_pages.png"
    settings = QgsLayoutExporter.ImageExportSettings()
    settings.dpi = 100
    assert QgsLayoutExporter(layout).exportToImage(str(image), settings) == QgsLayoutExporter.ExportResult.Success



def test_row_heights():
    """ The height of the rows is the height computed by QGIS: a cell with many owners is not cut """
    writer = PageWriter(QgsProject.instance(), "Title", "Subtitle")
    context = text_context(writer.layout)
    widths = [105.0, 87.0, 28.0]

    def fits(values: list[str], height: float) -> bool:
        """ True if QGIS draws the row in a frame of this height, with its grid """
        table = QgsLayoutItemManualTable.create(writer.layout)
        writer.layout.addMultiFrame(table)
        table.setResizeMode(QgsLayoutMultiFrame.ResizeMode.UseExistingFrames)
        table.setWrapBehavior(QgsLayoutTable.WrapBehavior.WrapText)
        table.setCellMargin(CELL_MARGIN)
        table.setContentTextFormat(text_format(CONTENT_SIZE))
        table.setShowGrid(True)
        table.setGridStrokeWidth(GRID_STROKE)
        table.setTableContents([[QgsTableCell(value) for value in values]])
        table.setColumnWidths([column_width(w) for w in widths])
        frame = QgsLayoutFrame(writer.layout, table)
        table.addFrame(frame)
        frame.attemptResize(QgsLayoutSize(sum(widths), height, QgsUnitTypes.LayoutUnit.LayoutMillimeters))
        table.refresh()
        return table.rowRange(context, 0) == (0, 1)

    owners = "\n".join(f"MME BEDOS/LILA NOEMIE {i}\n2 RUE DES RAPALHOUS 31450 DONNEVILLE" for i in range(4))
    rows = [
        # 9 lines: 4 owners with their address, then the invariant
        [owners + "\n2620088732 T", "Indivision simple\nAppartement\nUsufruitier", "Lot 3 : 29/10000"],
        ["M DUPONT/JEAN\n7 B RUE HENRI ROUZAUD 11100 NARBONNE\n2620088729 U", "-\nAppartement\nPropriétaire", ""],
        # A long text wrapped in its column
        ["MME DUPONT/MARIE " * 20, "Appartement", "Lot 1 : 35/10000"],
    ]
    for values in rows:
        height = writer.row_height(values, widths) + 2 * CELL_MARGIN + 2 * GRID_STROKE
        # The row is drawn in its computed height, but not in a smaller one
        assert fits(values, height + 0.001)
        assert not fits(values, height - 0.01)
