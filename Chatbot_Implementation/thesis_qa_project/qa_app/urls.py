from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('ask/', views.ask_question, name='ask_question'), # Our API endpoint
    path('download-pdf/', views.download_pdf, name='download_pdf'),
    path('panel-login/', views.custom_login_view, name='panel_login'),
    path('panel-dashboard/', views.custom_admin_view, name='panel_dashboard'),
    path('logout/', views.custom_logout_view, name='custom_logout'),
    path('ajax-login/', views.ajax_login_view, name='ajax_login'),
    
    path('panel-dashboard/start-crawl/', views.start_crawl_view, name='start_crawl'),
    path('panel-dashboard/crawl-status/', views.crawl_status_view, name='crawl_status'),
]