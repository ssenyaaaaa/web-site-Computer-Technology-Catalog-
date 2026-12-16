from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.product_list, name='product_list'),
    path('product/add/', views.product_create, name='product_create'),
    path('product/<int:pk>/', views.product_detail, name='product_detail'),
    path('product/<int:pk>/edit/', views.product_update, name='product_update'),
    path('product/<int:pk>/delete/', views.product_delete, name='product_delete'),

    # Вход и выход: готовые view из django.contrib.auth.
    # Свой шаблон входа задаём через template_name.
    path('login/', auth_views.LoginView.as_view(
        template_name='catalog/login.html',
        redirect_authenticated_user=True,  # вошедшего не пускаем на форму входа повторно
    ), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
]