from django.urls import include, path
from django.views.generic import RedirectView
from rest_framework.routers import DefaultRouter

from . import api, views, views_akses, views_agent, views_kinerja, views_koordinasi, views_map_insights, views_map_layers, views_tinjauan, views_weather

router = DefaultRouter()
router.register("wilayah", api.WilayahViewSet)
router.register("sel", api.SelViewSet, basename="sel")
router.register("sinyal", api.SinyalViewSet)

urlpatterns = [
    path("frontend/auth/", views.frontend_auth, name="frontend_auth"),
    path("frontend/state/", views.frontend_state, name="frontend_state"),
    path("frontend/map-insights/", views_map_insights.map_insights, name="frontend_map_insights"),
    path("frontend/map-layers/", views_map_layers.map_layers, name="frontend_map_layers"),
    path("frontend/weather-forecast/", views_weather.district_weather_forecast, name="frontend_weather_forecast"),
    path("frontend/agent/", views_agent.agent_chat, name="frontend_agent"),
    path("", RedirectView.as_view(pattern_name="peta", permanent=False)),
    path("peta/", views.peta, name="peta"),
    path("peta/data/", views.api_peta, name="api_peta"),
    path("peta/geo/", views.api_geo, name="api_geo"),
    path("mode/", views.ganti_mode, name="ganti_mode"),
    path("sumber-publik/", views.sumber_publik, name="sumber_publik"),
    path("sumber-publik/tarik/", views.tarik_sekarang, name="tarik_sekarang"),
    path("wilayah/<str:kode>/", views.wilayah_detail, name="wilayah"),
    path("sinyal/", views.sinyal_list, name="sinyal"),
    path("sinyal/<int:pk>/status/", views.sinyal_status, name="sinyal_status"),
    path("unggah/", views.unggah, name="unggah"),
    path("unggah/bebas/", views.unggah_bebas, name="unggah_bebas"),
    path("unggah/bebas/<int:pk>/", views.berkas_detail, name="berkas_detail"),
    path("unggah/bebas/<int:pk>/asli/", views.berkas_unduh, name="berkas_unduh"),
    path("unggah/<int:pk>/", views.unggahan_detail, name="unggahan_detail"),
    path("unggah/<int:pk>/impor/", views.unggahan_impor, name="unggahan_impor"),
    path("unggah/<int:pk>/tarik/", views.unggahan_tarik, name="unggahan_tarik"),
    path("template/<str:kode>.csv", views.template_csv, name="template_csv"),
    path("kelengkapan/", views.kelengkapan, name="kelengkapan"),
    path("ekspor/", views.ekspor, name="ekspor"),
    path("mulai/", views_koordinasi.setelah_masuk, name="setelah_masuk"),
    path("koordinasi/", views_koordinasi.koordinasi, name="koordinasi"),
    path("koordinasi/baru/", views_koordinasi.pesan_baru, name="pesan_baru"),
    path("sinyal/<int:pk>/notifikasi/", views_koordinasi.notifikasi_kirim, name="notifikasi_kirim"),
    path("koordinasi/<int:pk>/tanggapi/", views_koordinasi.notifikasi_tanggapi, name="notifikasi_tanggapi"),
    path("audit/", views.audit, name="audit"),
    path("akses/", views_akses.akses, name="akses"),
    path("kinerja/", views_kinerja.kinerja_sistem, name="kinerja"),
    path("prakiraan/", views.prakiraan_halaman, name="prakiraan"),
    path("prakiraan/provinsi/<str:kode>/", views.prakiraan_provinsi, name="prakiraan_provinsi"),
    path("prakiraan/uji/", views.prakiraan_uji, name="prakiraan_uji"),
    path("tinjauan/", views_tinjauan.tinjauan, name="tinjauan"),
    path("buletin/", views_tinjauan.buletin, name="buletin"),
    path("tinjauan/catat/", views_tinjauan.tinjauan_catat, name="tinjauan_catat"),
    path("tinjauan/komentar/", views_tinjauan.tinjauan_komentar, name="tinjauan_komentar"),
    path("tentang/", views.tentang, name="tentang"),
    path("api/v1/", include(router.urls)),
]
