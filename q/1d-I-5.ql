[out:json][timeout:170][bbox:42.10,25.40,42.60,25.80];
way["highway"~"^(motorway|trunk|primary|secondary|tertiary)$"]["ref"~"^ *(([IІӀ]{1,3}) *- *)?5 *(;|$)"]->.w;
.w out tags geom;
node(around.w:60)["highway"="milestone"];
out;
