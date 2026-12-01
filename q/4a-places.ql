[out:json][timeout:170];
area["ISO3166-1"="BG"][admin_level=2]->.a;
node["place"]["name"~"^(Камчия|Багренци|Нова Загора|Асеновград|Ветрен|Аврен|Близнаци|Старо Оряхово|Шкорпиловци)$"](area.a);
out tags;
nwr["tourism"]["name"~"Камчия"](area.a);
out center tags;
