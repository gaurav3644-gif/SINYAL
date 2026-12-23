import json

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand

from surveilans.models import Wilayah
from surveilans.peran import SEMUA_PERAN
from surveilans.sumber import pastikan_sumber


class Command(BaseCommand):
    help = "Muat master wilayah (GeoJSON + tetangga), daftar sumber data, dan grup peran."

    def add_arguments(self, parser):
        parser.add_argument("--file", default=str(settings.BASE_DIR / "data" / "wilayah_nasional.geojson"))
        parser.add_argument("--if-empty", action="store_true", help="Skip when district boundaries already exist")

    def handle(self, *args, **opts):
        fc = json.load(open(opts["file"], encoding="utf-8"))
        if opts["if_empty"]:
            stored = dict(Wilayah.objects.values_list("kode", "geojson"))
            if all(
                (geometry := stored.get(feature["properties"]["kode"]))
                and geometry.get("type") in {"Polygon", "MultiPolygon"}
                and geometry.get("coordinates")
                for feature in fc["features"]
            ):
                return
        for f in fc["features"]:
            p = f["properties"]
            Wilayah.objects.update_or_create(kode=p["kode"], defaults={
                "nama": p["nama"], "jenis": p["jenis"], "provinsi": p["provinsi"], "geojson": f["geometry"],
                "titik_lon": (p.get("titik") or [None, None])[0], "titik_lat": (p.get("titik") or [None, None])[1]})
        for f in fc["features"]:
            w = Wilayah.objects.get(kode=f["properties"]["kode"])
            w.tetangga.set(Wilayah.objects.filter(kode__in=f["properties"]["tetangga"]))
        pastikan_sumber()
        for g in SEMUA_PERAN:
            Group.objects.get_or_create(name=g)
        self.stdout.write(self.style.SUCCESS(f"{len(fc['features'])} wilayah, sumber data, dan grup peran dimuat."))
