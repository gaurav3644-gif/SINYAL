"""REST API baca-saja (DRF) untuk integrasi/analisis lanjutan."""
from rest_framework import serializers, viewsets

from .models import SelSkor, Sinyal, Wilayah


class WilayahSerializer(serializers.ModelSerializer):
    tetangga = serializers.SlugRelatedField(many=True, read_only=True, slug_field="kode")

    class Meta:
        model = Wilayah
        fields = ["kode", "nama", "jenis", "provinsi", "tetangga"]


class SelSerializer(serializers.ModelSerializer):
    class Meta:
        model = SelSkor
        fields = ["wilayah", "tahun", "minggu", "skor", "manusia_aktif", "hewan_aktif", "lingkungan_aktif",
                  "ada_data_manusia", "ada_data_hewan", "ada_data_lingkungan", "alasan"]


class SinyalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sinyal
        fields = ["id", "wilayah", "tahun", "minggu", "status", "catatan", "diperbarui"]


class WilayahViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Wilayah.objects.prefetch_related("tetangga")
    serializer_class = WilayahSerializer


class SelViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = SelSerializer

    def get_queryset(self):
        qs = SelSkor.objects.all().order_by("tahun", "minggu", "wilayah_id")
        p = self.request.query_params
        for f in ("tahun", "minggu"):
            if p.get(f, "").isdigit():
                qs = qs.filter(**{f: int(p[f])})
        if p.get("wilayah"):
            qs = qs.filter(wilayah_id=p["wilayah"])
        if p.get("skor_min", "").isdigit():
            qs = qs.filter(skor__gte=int(p["skor_min"]))
        return qs[:5000]


class SinyalViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Sinyal.objects.all()
    serializer_class = SinyalSerializer
