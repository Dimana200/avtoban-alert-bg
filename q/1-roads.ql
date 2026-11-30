[out:json][timeout:400];
area["ISO3166-1"="BG"][admin_level=2]->.a;
way["highway"]["ref"~"(^|;) *(III-208|I-4|II-81|I-5) *(;|$)"](area.a)->.w;
.w out tags geom;
node(around.w:60)["highway"="milestone"];
out;
