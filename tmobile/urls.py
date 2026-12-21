from django.urls import path
from tmobile import views

app_name = 'tmobile'
urlpatterns = [
    path('script/', views.script_tmobile, name="script_tmobile"),
    # 16-Dec-2026 Sarfraz A. Raja: Test Script tab - features under test (tmo_ix/test_features.py), main tool unchanged. TO REVERT: remove this line.
    path('script-test/', views.script_tmobile, {'test_mode': True}, name="script_tmobile_test"),
    path('sitelist/', views.sitelist_tmobile, name="sitelist_tmobile"),
    path('convert/', views.convert_tmobile, name="convert_tmobile"),
    path('convert/template/', views.convert_template_tmobile, name="convert_template_tmobile"),
    path('compare/', views.compare_tmobile, name="compare_tmobile"),  # 07-Dec-2026 XML Compare (Sawan, UST)
    ]

# from django.conf import settings
# from django.conf.urls.static import static
# urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
# urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
