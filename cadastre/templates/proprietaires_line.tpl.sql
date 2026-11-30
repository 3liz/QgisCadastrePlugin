-- Owner: right, number, civility, usage name and first name, birth name ("née") if it is different,
-- and denomination, which is the birth name of a physical person since the MAJIC format 2015
SELECT Coalesce(ccodro_lib, '') || ' - ' || p.dnuper || ' - ' || trim(Coalesce(p.dqualp, '')) || ' '
|| CASE
  WHEN trim(p.dnomus) != trim(p.dnomlp)
  THEN Coalesce(trim(p.dnomus) || '/' || trim(p.dprnus) || ', née ', '')
  ELSE ''
END
|| trim(Coalesce(p.ddenom, '')) AS mainprop,
-- Spouse, only for the data before 2016, without usage name: epxnee is empty since then
CASE
  WHEN epxnee = 'NEE' AND trim(Coalesce(p.dnomus, '')) = ''
  THEN 'EP ' || trim(Coalesce(dnomlp, '')) || ' ' || trim(Coalesce(dprnlp, ''))
  ELSE ''
END AS epousede,
trim(Coalesce(p.dlign3, '')) || ' / ' || replace(ltrim(trim(Coalesce(p.dlign4, '')), '0') || ' ' || trim(Coalesce(p.dlign5, '')) || ' ' || trim(Coalesce(p.dlign6, '')), '  ', ' ') AS adrprop,
CASE
  WHEN jdatnss IS NOT NULL
  THEN ' Né(e) le ' || jdatnss || ' à ' || coalesce(p.dldnss, '')
  ELSE ''
END AS nele
FROM $schema"proprietaire" p
INNER JOIN $schema"ccodro" cc ON cc.ccodro = p.ccodro
WHERE 2>1
$and
