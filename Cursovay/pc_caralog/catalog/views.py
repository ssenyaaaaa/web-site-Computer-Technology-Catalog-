from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import ProductForm
from .models import Category, Product

# Допустимые варианты сортировки: ключ из URL → (поле для order_by, подпись в списке)
DEFAULT_SORT = 'name'
SORT_OPTIONS = {
    'name': ('name', 'По названию (А–Я)'),
    'price_asc': ('price', 'Сначала дешёвые'),
    'price_desc': ('-price', 'Сначала дорогие'),
    'new': ('-created_at', 'Сначала новые'),
}
MAX_PRICE = Decimal('99999999.99')  # предел поля price: max_digits=10, decimal_places=2


def parse_price(raw):
    """Превращает строку из URL в Decimal.
    При некорректном вводе бросает ValueError с понятным текстом."""
    try:
        value = Decimal(raw.replace(',', '.'))  # допускаем запятую: 1500,50
    except InvalidOperation:
        raise ValueError('нужно ввести число') from None
    # Decimal принимает и 'NaN', 'Infinity': отсекаем их проверкой is_finite()
    if not value.is_finite() or value < 0 or value > MAX_PRICE:
        raise ValueError('значение должно быть от 0 до 99 999 999')
    return value


def product_list(request):
    """Список товаров: категория + поиск + диапазон цены + сортировка.
    Доступен всем посетителям (без входа)."""
    category_param = request.GET.get('category', '').strip()
    query = request.GET.get('q', '').strip()
    price_min_raw = request.GET.get('price_min', '').strip()
    price_max_raw = request.GET.get('price_max', '').strip()
    sort_key = request.GET.get('sort', DEFAULT_SORT)

    products = Product.objects.select_related('category')

    # --- Категория ---
    selected_category = None
    if category_param.isdigit():
        selected_category = int(category_param)
        products = products.filter(category_id=selected_category)

    # --- Поиск ---
    # SQLite сравнивает без учёта регистра только латиницу, поэтому icontains не найдёт
    # «видеокарта» в «Видеокарта». Подходящие id отбираем в Python через casefold().
    if query:
        needle = query.casefold()
        matched_ids = [
            pk for pk, name, description
            in Product.objects.values_list('pk', 'name', 'description')
            if needle in name.casefold() or needle in description.casefold()
        ]
        products = products.filter(pk__in=matched_ids)

    # --- Цена: пользовательский ввод проверяем через try/except ---
    price_min = price_max = None
    if price_min_raw:
        try:
            price_min = parse_price(price_min_raw)
        except ValueError as error:
            messages.error(request, f'Поле «Цена от»: {error}.')
            price_min_raw = ''  # некорректное значение не подставляем обратно
    if price_max_raw:
        try:
            price_max = parse_price(price_max_raw)
        except ValueError as error:
            messages.error(request, f'Поле «Цена до»: {error}.')
            price_max_raw = ''
    if price_min is not None and price_max is not None and price_min > price_max:
        messages.error(request, 'Значение «Цена от» не может быть больше «Цена до».')
        price_min = price_max = None
        price_min_raw = price_max_raw = ''

    if price_min is not None:
        products = products.filter(price__gte=price_min)  # price >= price_min
    if price_max is not None:
        products = products.filter(price__lte=price_max)  # price <= price_max

    # --- Сортировка: только из белого списка (защита от произвольных значений) ---
    if sort_key not in SORT_OPTIONS:
        sort_key = DEFAULT_SORT
    products = products.order_by(SORT_OPTIONS[sort_key][0], 'pk')

    # --- Параметры, которые нужно сохранять в ссылках категорий ---
    params = {}
    if query:
        params['q'] = query
    if price_min_raw:
        params['price_min'] = price_min_raw
    if price_max_raw:
        params['price_max'] = price_max_raw
    if sort_key != DEFAULT_SORT:
        params['sort'] = sort_key

    context = {
        'products': products,
        'categories': Category.objects.all().order_by('name'),
        'selected_category': selected_category,
        'q': query,
        'price_min': price_min_raw,
        'price_max': price_max_raw,
        'sort': sort_key,
        'sort_options': [(key, option[1]) for key, option in SORT_OPTIONS.items()],
        'base_qs': urlencode(params),  # например: q=msi&sort=price_asc
        'has_filters': bool(params or selected_category),
    }
    return render(request, 'catalog/product_list.html', context)


def product_detail(request, pk):
    """Детальная страница. Доступна всем.
    prefetch_related загружает все характеристики одним дополнительным запросом."""
    product = get_object_or_404(
        Product.objects.select_related('category').prefetch_related('specifications'),
        pk=pk,
    )
    return render(request, 'catalog/product_detail.html', {'product': product})


# Три view ниже изменяют данные, поэтому закрыты декоратором @login_required:
# гость будет перенаправлен на /login/?next=<адрес, который он открывал>.
@login_required
def product_create(request):
    """Создание товара. GET показывает пустую форму, POST обрабатывает данные."""
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():  # запускает все проверки из forms.py
            product = form.save()
            messages.success(request, f'Устройство «{product.name}» добавлено.')
            return redirect('product_detail', pk=product.pk)
    else:
        form = ProductForm()
    return render(request, 'catalog/product_form.html', {
        'form': form,
        'title': 'Добавить устройство',
        'cancel_url': reverse('product_list'),
    })


@login_required
def product_update(request, pk):
    """Редактирование: та же форма, но привязанная к существующему объекту (instance)."""
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, 'Изменения сохранены.')
            return redirect('product_detail', pk=product.pk)
    else:
        form = ProductForm(instance=product)
    return render(request, 'catalog/product_form.html', {
        'form': form,
        'title': f'Редактирование: {product.name}',
        'cancel_url': reverse('product_detail', args=[product.pk]),
    })


@login_required
def product_delete(request, pk):
    """Удаление. GET показывает страницу подтверждения, удаляет только POST-запрос."""
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        name = product.name
        product.delete()
        messages.success(request, f'Устройство «{name}» удалено.')
        return redirect('product_list')
    return render(request, 'catalog/product_confirm_delete.html', {'product': product})