[out:json][timeout:170][bbox:42.95,24.20,43.35,26.60];
way["highway"]["ref"~"(^|;) *I-4 *(;|$)"]->.w;
.w out tags geom;
node(around.w:60)["highway"="milestone"];
out;
