from django.urls import path
from . import views

urlpatterns = [
    path('', views.login_view, name='home'),
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('bookings/', views.bookings_view, name='bookings'),
    path('egate/', views.egate_view, name='egate'),
    path('yard/', views.yard_view, name='yard'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
]