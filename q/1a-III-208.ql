[out:json][timeout:170][bbox:42.55,27.00,42.85,27.50];
way["highway"~"^(motorway|trunk|primary|secondary|tertiary)$"]["ref"~"^ *(([IІӀ]{1,3}) *- *)?208 *(;|$)"]->.w;
.w out tags geom;
node(around.w:60)["highway"="milestone"];
out;
