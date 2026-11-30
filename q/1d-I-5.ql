[out:json][timeout:170][bbox:42.10,25.40,42.60,25.80];
way["highway"]["ref"~"(^|;) *I-5 *(;|$)"]->.w;
.w out tags geom;
node(around.w:60)["highway"="milestone"];
out;
