import shutil
import tempfile
from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from decimal import Decimal
from django.contrib.auth import get_user_model

from django.test import TestCase
from django.urls import reverse

from .forms import ProductForm
from .models import Category, Product, Specification


class BaseTestCase(TestCase):
    """Общие тестовые данные. setUp запускается перед КАЖДЫМ тестом,
    Django использует отдельную временную базу, и рабочие данные не затрагиваются."""

    def setUp(self):
        self.cat_gpu = Category.objects.create(name='Видеокарты')
        self.cat_cpu = Category.objects.create(name='Процессоры')
        self.gpu = Product.objects.create(
            category=self.cat_gpu, name='Видеокарта MSI RTX 3050',
            description='Игровая видеокарта', price=27999, stock=2)
        self.cpu5 = Product.objects.create(
            category=self.cat_cpu, name='Процессор AMD Ryzen 5 5600',
            description='Шесть ядер', price=11900, stock=10)
        self.cpu7 = Product.objects.create(
            category=self.cat_cpu, name='Процессор AMD Ryzen 7 7700X',
            description='Восемь ядер', price=27500, stock=0)  # нет в наличии

    def valid_data(self, **overrides):
        """Корректные данные формы; нужное поле можно подменить."""
        data = {
            'category': self.cat_gpu.pk, 'name': 'Видеокарта Gigabyte RTX 4060',
            'description': 'Новая видеокарта', 'price': '36500.00', 'stock': 5,
        }
        data.update(overrides)
        return data


# ---------- 1. Модели ----------
class ModelTests(BaseTestCase):

    def test_str_methods(self):
        """__str__ возвращает понятные строки (полиморфизм)."""
        self.assertEqual(str(self.cat_gpu), 'Видеокарты')
        self.assertEqual(str(self.gpu), 'Видеокарта MSI RTX 3050')
        spec = Specification.objects.create(product=self.gpu, name='Память', value='8 ГБ')
        self.assertEqual(str(spec), 'Память: 8 ГБ')

    def test_is_available(self):
        self.assertTrue(self.gpu.is_available)
        self.assertFalse(self.cpu7.is_available)

    def test_price_display(self):
        self.assertEqual(self.gpu.price_display, '27 999 сом')

    def test_dates_are_set_automatically(self):
        """Поля из абстрактной базы TimeStampedModel заполняются сами."""
        self.assertIsNotNone(self.gpu.created_at)
        self.assertIsNotNone(self.gpu.updated_at)

    def test_cascade_delete(self):
        """Удаление категории удаляет её товары и их характеристики."""
        Specification.objects.create(product=self.gpu, name='Память', value='8 ГБ')
        self.cat_gpu.delete()
        self.assertFalse(Product.objects.filter(pk=self.gpu.pk).exists())
        self.assertEqual(Specification.objects.count(), 0)


# ---------- 2. Список: поиск, фильтр, сортировка ----------
class ProductListTests(BaseTestCase):

    def get_products(self, query=''):
        response = self.client.get(reverse('product_list') + query)
        self.assertEqual(response.status_code, 200)
        return list(response.context['products']), response

    def test_list_shows_all_products(self):
        products, response = self.get_products()
        self.assertEqual(len(products), 3)
        self.assertTemplateUsed(response, 'catalog/product_list.html')

    def test_filter_by_category(self):
        products, _ = self.get_products(f'?category={self.cat_gpu.pk}')
        self.assertEqual(products, [self.gpu])

    def test_search_by_name_is_case_insensitive(self):
        products, _ = self.get_products('?q=RYZEN 7')
        self.assertEqual(products, [self.cpu7])

    def test_search_by_description(self):
        products, _ = self.get_products('?q=Игровая')
        self.assertEqual(products, [self.gpu])
    def test_search_cyrillic_lowercase(self):
        """Регрессия: «видеокарта» должна находить «Видеокарта»
        (в SQLite icontains не различает регистр кириллицы)."""
        products, _ = self.get_products('?q=видеокарта')
        self.assertEqual(products, [self.gpu])

    def test_search_cyrillic_uppercase(self):
        products, _ = self.get_products('?q=ПРОЦЕССОР')
        self.assertEqual(products, [self.cpu5, self.cpu7])

    def test_search_and_category_together(self):
        products, _ = self.get_products(f'?category={self.cat_cpu.pk}&q=ryzen 7')
        self.assertEqual(products, [self.cpu7])

    def test_empty_result_shows_message(self):
        """Ошибочный/несуществующий запрос: страница открывается, выводится заглушка."""
        products, response = self.get_products('?q=несуществующее')
        self.assertEqual(products, [])
        self.assertContains(response, 'Товары не найдены')

    def test_invalid_category_is_ignored(self):
        """Мусор в параметре category не ломает страницу."""
        products, _ = self.get_products('?category=abc')
        self.assertEqual(len(products), 3)

    def test_sort_price_ascending(self):
        products, _ = self.get_products('?sort=price_asc')
        self.assertEqual(products, [self.cpu5, self.cpu7, self.gpu])

    def test_sort_price_descending(self):
        products, _ = self.get_products('?sort=price_desc')
        self.assertEqual(products, [self.gpu, self.cpu7, self.cpu5])

    def test_unknown_sort_falls_back_to_default(self):
        """Произвольное значение sort не попадает в запрос к базе."""
        products, _ = self.get_products('?sort=hack')
        self.assertEqual(products, [self.gpu, self.cpu5, self.cpu7])  # по названию

    def test_price_range(self):
        products, _ = self.get_products('?price_min=20000&price_max=30000&sort=price_asc')
        self.assertEqual(products, [self.cpu7, self.gpu])

    def test_price_accepts_comma(self):
        products, _ = self.get_products('?price_min=27500,0&sort=price_asc')
        self.assertEqual(products, [self.cpu7, self.gpu])


# ---------- 3. Список: ошибочный ввод цены ----------
class PriceValidationTests(BaseTestCase):

    def assert_price_error(self, query, text):
        """Страница открывается (200, без падения), показывает ошибку и все товары."""
        response = self.client.get(reverse('product_list') + query)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, text)
        self.assertEqual(len(response.context['products']), 3)

    def test_price_not_a_number(self):
        self.assert_price_error('?price_min=abc', 'нужно ввести число')

    def test_price_negative(self):
        self.assert_price_error('?price_max=-5', 'значение должно быть от 0')

    def test_price_nan(self):
        """'nan' Decimal разбирает без ошибки, поэтому его отсекает is_finite()."""
        self.assert_price_error('?price_min=nan', 'значение должно быть от 0')

    def test_price_too_large(self):
        self.assert_price_error('?price_max=1e20', 'значение должно быть от 0')

    def test_min_greater_than_max(self):
        self.assert_price_error('?price_min=50000&price_max=1000', 'не может быть больше')


# ---------- 4. Детальная страница ----------
class ProductDetailTests(BaseTestCase):

    def test_detail_page_shows_product_and_specs(self):
        Specification.objects.create(product=self.gpu, name='Объём памяти', value='8 ГБ')
        response = self.client.get(reverse('product_detail', args=[self.gpu.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Видеокарта MSI RTX 3050')
        self.assertContains(response, 'Объём памяти')
        self.assertContains(response, '8 ГБ')

    def test_out_of_stock_label(self):
        response = self.client.get(reverse('product_detail', args=[self.cpu7.pk]))
        self.assertContains(response, 'Нет в наличии')

    def test_detail_of_missing_product_returns_404(self):
        """Ошибочные данные: несуществующий id."""
        response = self.client.get(reverse('product_detail', args=[9999]))
        self.assertEqual(response.status_code, 404)


# ---------- 5. Формы: добавление, изменение, удаление ----------
class ProductFormTests(BaseTestCase):
    def setUp(self):
        super().setUp()  # тестовые категории и товары из BaseTestCase
        user = get_user_model().objects.create_user('tester', password='pass12345')
        self.client.force_login(user)  # все тесты форм выполняем от имени вошедшего

    def test_create_valid_product(self):
        response = self.client.post(reverse('product_create'), self.valid_data(), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Product.objects.filter(name='Видеокарта Gigabyte RTX 4060').exists())
        self.assertContains(response, 'добавлено')  # сообщение об успехе

    def test_create_with_zero_price_is_rejected(self):
        form = ProductForm(self.valid_data(price='0'))
        self.assertFalse(form.is_valid())
        self.assertIn('price', form.errors)

    def test_create_with_negative_price_is_rejected(self):
        form = ProductForm(self.valid_data(price='-100'))
        self.assertFalse(form.is_valid())
        self.assertIn('Цена должна быть больше нуля.', form.errors['price'])

    def test_create_with_short_name_is_rejected(self):
        form = ProductForm(self.valid_data(name='ab'))
        self.assertFalse(form.is_valid())
        self.assertIn('name', form.errors)

    def test_create_with_negative_stock_is_rejected(self):
        form = ProductForm(self.valid_data(stock=-1))
        self.assertFalse(form.is_valid())
        self.assertIn('stock', form.errors)

    def test_create_with_empty_fields_is_rejected(self):
        form = ProductForm({})
        self.assertFalse(form.is_valid())
        for field in ('category', 'name', 'description', 'price', 'stock'):
            self.assertIn(field, form.errors)

    def test_invalid_post_does_not_create_product(self):
        """При ошибке формы товар не создаётся, страница показывает форму с ошибками."""
        before = Product.objects.count()
        response = self.client.post(reverse('product_create'), self.valid_data(price='0'))
        self.assertEqual(response.status_code, 200)  # форма показана заново, без redirect
        self.assertEqual(Product.objects.count(), before)

    def test_duplicate_name_in_same_category_is_rejected(self):
        form = ProductForm(self.valid_data(name='видеокарта msi rtx 3050'))  # другой регистр
        self.assertFalse(form.is_valid())
        self.assertIn('name', form.errors)

    def test_same_name_in_other_category_is_allowed(self):
        form = ProductForm(self.valid_data(category=self.cat_cpu.pk,
                                           name='Видеокарта MSI RTX 3050'))
        self.assertTrue(form.is_valid())

    def test_update_product(self):
        data = self.valid_data(name=self.gpu.name, price='30000')  # своё имя не считается дубликатом
        response = self.client.post(reverse('product_update', args=[self.gpu.pk]), data)
        self.assertEqual(response.status_code, 302)
        self.gpu.refresh_from_db()
        self.assertEqual(self.gpu.price, Decimal('30000.00'))

    def test_update_with_invalid_data_keeps_old_values(self):
        data = self.valid_data(name=self.gpu.name, price='-1')
        self.client.post(reverse('product_update', args=[self.gpu.pk]), data)
        self.gpu.refresh_from_db()
        self.assertEqual(self.gpu.price, Decimal('27999.00'))

    def test_delete_get_does_not_delete(self):
        """Удалять по обычной ссылке (GET) нельзя: только подтверждение через POST."""
        response = self.client.get(reverse('product_delete', args=[self.gpu.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Product.objects.filter(pk=self.gpu.pk).exists())

    def test_delete_post_deletes(self):
        response = self.client.post(reverse('product_delete', args=[self.gpu.pk]))
        self.assertRedirects(response, reverse('product_list'))
        self.assertFalse(Product.objects.filter(pk=self.gpu.pk).exists())

    def test_delete_missing_product_returns_404(self):
        response = self.client.post(reverse('product_delete', args=[9999]))
        self.assertEqual(response.status_code, 404)

        # ---------- 6. Доступ: вход и права ----------
class AuthTests(BaseTestCase):

    def login_url_for(self, path):
        """Ожидаемый адрес редиректа: /login/?next=<путь>."""
        return f"{reverse('login')}?next={path}"

    def test_anonymous_can_view_catalog_and_detail(self):
        """Просмотр открыт всем."""
        self.assertEqual(self.client.get(reverse('product_list')).status_code, 200)
        self.assertEqual(
            self.client.get(reverse('product_detail', args=[self.gpu.pk])).status_code, 200)

    def test_anonymous_redirected_from_create(self):
        url = reverse('product_create')
        self.assertRedirects(self.client.get(url), self.login_url_for(url))

    def test_anonymous_redirected_from_update_and_delete(self):
        for name in ('product_update', 'product_delete'):
            url = reverse(name, args=[self.gpu.pk])
            self.assertRedirects(self.client.get(url), self.login_url_for(url))

    def test_anonymous_post_does_not_create_product(self):
        before = Product.objects.count()
        response = self.client.post(reverse('product_create'), {
            'category': self.cat_gpu.pk, 'name': 'Взлом', 'description': 'x',
            'price': '100', 'stock': 1})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Product.objects.count(), before)

    def test_anonymous_post_does_not_delete_product(self):
        self.client.post(reverse('product_delete', args=[self.gpu.pk]))
        self.assertTrue(Product.objects.filter(pk=self.gpu.pk).exists())

    def test_edit_buttons_hidden_for_anonymous(self):
        response = self.client.get(reverse('product_detail', args=[self.gpu.pk]))
        self.assertNotContains(response, 'Редактировать')
        self.assertNotContains(response, 'Удалить')

    def test_edit_buttons_visible_after_login(self):
        user = get_user_model().objects.create_user('tester', password='pass12345')
        self.client.force_login(user)
        response = self.client.get(reverse('product_detail', args=[self.gpu.pk]))
        self.assertContains(response, 'Редактировать')
        self.assertContains(response, 'Удалить')

    def test_login_with_correct_password(self):
        get_user_model().objects.create_user('tester', password='pass12345')
        response = self.client.post(reverse('login'),
                                    {'username': 'tester', 'password': 'pass12345'})
        self.assertRedirects(response, reverse('product_list'))

    def test_login_with_wrong_password_fails(self):
        """Ошибочные данные: неверный пароль, вход не выполняется."""
        get_user_model().objects.create_user('tester', password='pass12345')
        response = self.client.post(reverse('login'),
                                    {'username': 'tester', 'password': 'wrong'})
        self.assertEqual(response.status_code, 200)  # форма показана снова
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_logout_works_only_via_post(self):
        user = get_user_model().objects.create_user('tester', password='pass12345')
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)
        response = self.client.post(reverse('logout'))
        self.assertRedirects(response, reverse('product_list'))
        self.assertNotIn('_auth_user_id', self.client.session)

        # ---------- 7. Изображения ----------
TEMP_MEDIA = tempfile.mkdtemp()  # временная папка: тесты не засоряют реальную media/


def make_image(name='test.png'):
    """Настоящий PNG 10×10, созданный в памяти."""
    buffer = BytesIO()
    Image.new('RGB', (10, 10), 'red').save(buffer, format='PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ImageTests(BaseTestCase):

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        super().setUp()
        user = get_user_model().objects.create_user('tester', password='pass12345')
        self.client.force_login(user)

    def test_create_product_with_image(self):
        response = self.client.post(reverse('product_create'),
                                    self.valid_data(image=make_image()))
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(name='Видеокарта Gigabyte RTX 4060')
        self.assertTrue(product.image.name.startswith('products/'))

    def test_card_shows_image(self):
        self.client.post(reverse('product_create'), self.valid_data(image=make_image()))
        response = self.client.get(reverse('product_list'))
        self.assertContains(response, '<img')

    def test_card_without_image_shows_placeholder(self):
        response = self.client.get(reverse('product_list'))
        self.assertNotContains(response, '<img')
        self.assertContains(response, 'card__image')

    def test_fake_image_is_rejected(self):
        """Ошибочные данные: текст под видом картинки."""
        fake = SimpleUploadedFile('virus.png', b'not an image', content_type='image/png')
        form = ProductForm(self.valid_data(), {'image': fake})
        self.assertFalse(form.is_valid())
        self.assertIn('image', form.errors)

    def test_too_large_image_is_rejected(self):
        with patch('catalog.forms.MAX_IMAGE_SIZE', 10):  # лимит 10 байт вместо 2 МБ
            form = ProductForm(self.valid_data(), {'image': make_image()})
            self.assertFalse(form.is_valid())
            self.assertIn('image', form.errors)