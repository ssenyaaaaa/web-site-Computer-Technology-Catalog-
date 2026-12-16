from django.contrib import admin

from .models import Category, Product, Specification


class SpecificationInline(admin.TabularInline):
    """Характеристики редактируются прямо на странице устройства."""
    model = Specification
    extra = 3  # сколько пустых строк показывать


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name',)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'price', 'stock')
    list_filter = ('category',)
    search_fields = ('name',)
    inlines = [SpecificationInline]  # подключаем вложенные характеристики