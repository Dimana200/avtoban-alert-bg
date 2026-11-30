[out:json][timeout:170];
area["ISO3166-1"="BG"][admin_level=2]->.a;
nwr["amenity"="fuel"]["name"~"Орел|Orel",i](area.a);
out center tags;
nwr["amenity"="fuel"](42.25,25.45,42.50,25.75);
out center tags;
nwr["amenity"="fuel"](42.60,27.05,42.80,27.45);
out center tags;
