[out:json][timeout:170][bbox:43.20,22.90,43.90,23.60];
way["highway"~"^(motorway|trunk|primary|secondary|tertiary)$"]["ref"~"^ *(([IІӀ]{1,3}) *- *)?81 *(;|$)"]->.w;
.w out tags geom;
node(around.w:60)["highway"="milestone"];
out;
