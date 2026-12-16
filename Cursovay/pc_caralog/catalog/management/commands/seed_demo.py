from django.core.management.base import BaseCommand
from django.db import transaction

from catalog.models import Category, Product, Specification

# Демонстрационные данные: категория → список устройств.
# Цены в сомах. У одного товара stock = 0, чтобы показать статус «Нет в наличии».
DEMO_DATA = {
    'Видеокарты': [
        {
            'name': 'Видеокарта Gigabyte GeForce RTX 4060 Gaming OC 8G',
            'description': 'Современная видеокарта для игр в Full HD и QHD с поддержкой трассировки лучей.',
            'price': 36500, 'stock': 5,
            'specs': {'Объём памяти': '8 ГБ', 'Тип памяти': 'GDDR6', 'Шина памяти': '128 бит',
                      'Интерфейс': 'PCIe 4.0 x8'},
        },
        {
            'name': 'Видеокарта ASUS Dual GeForce RTX 4070 SUPER 12GB',
            'description': 'Производительная видеокарта для игр в QHD и работы с графикой.',
            'price': 68900, 'stock': 3,
            'specs': {'Объём памяти': '12 ГБ', 'Тип памяти': 'GDDR6X', 'Шина памяти': '192 бит',
                      'Интерфейс': 'PCIe 4.0 x16'},
        },
        {
            'name': 'Видеокарта Sapphire Pulse Radeon RX 7600 8GB',
            'description': 'Доступная видеокарта AMD для игр в Full HD.',
            'price': 31900, 'stock': 4,
            'specs': {'Объём памяти': '8 ГБ', 'Тип памяти': 'GDDR6', 'Шина памяти': '128 бит',
                      'Интерфейс': 'PCIe 4.0 x8'},
        },
    ],
    'Процессоры': [
        {
            'name': 'Процессор AMD Ryzen 5 5600',
            'description': 'Шестиядерный процессор для сборки недорогого игрового ПК на платформе AM4.',
            'price': 11900, 'stock': 10,
            'specs': {'Сокет': 'AM4', 'Количество ядер': '6', 'Количество потоков': '12',
                      'Тепловыделение': '65 Вт'},
        },
        {
            'name': 'Процессор AMD Ryzen 7 7700X',
            'description': 'Восьмиядерный процессор нового поколения на платформе AM5.',
            'price': 27500, 'stock': 0,
            'specs': {'Сокет': 'AM5', 'Количество ядер': '8', 'Количество потоков': '16',
                      'Тепловыделение': '105 Вт'},
        },
        {
            'name': 'Процессор Intel Core i5-12400F',
            'description': 'Популярный процессор для игровых и офисных компьютеров, без встроенной графики.',
            'price': 12800, 'stock': 8,
            'specs': {'Сокет': 'LGA1700', 'Количество ядер': '6', 'Количество потоков': '12',
                      'Тепловыделение': '65 Вт'},
        },
        {
            'name': 'Процессор Intel Core i7-13700K',
            'description': 'Мощный процессор с разблокированным множителем для разгона.',
            'price': 34900, 'stock': 2,
            'specs': {'Сокет': 'LGA1700', 'Количество ядер': '16', 'Количество потоков': '24',
                      'Тепловыделение': '125 Вт'},
        },
    ],
    'Ноутбуки': [
        {
            'name': 'Ноутбук Lenovo IdeaPad Slim 3 15',
            'description': 'Тонкий ноутбук для учёбы и работы с большим экраном.',
            'price': 52900, 'stock': 6,
            'specs': {'Диагональ экрана': '15.6"', 'Оперативная память': '16 ГБ',
                      'Накопитель': 'SSD 512 ГБ', 'Операционная система': 'Без ОС'},
        },
        {
            'name': 'Ноутбук ASUS Vivobook 15',
            'description': 'Лёгкий ноутбук для повседневных задач и учёбы.',
            'price': 49900, 'stock': 7,
            'specs': {'Диагональ экрана': '15.6"', 'Оперативная память': '16 ГБ',
                      'Накопитель': 'SSD 512 ГБ', 'Операционная система': 'Без ОС'},
        },
        {
            'name': 'Ноутбук Acer Aspire 5',
            'description': 'Универсальный ноутбук с IPS-экраном для работы и развлечений.',
            'price': 54900, 'stock': 3,
            'specs': {'Диагональ экрана': '15.6"', 'Оперативная память': '16 ГБ',
                      'Накопитель': 'SSD 512 ГБ', 'Операционная система': 'Без ОС'},
        },
        {
            'name': 'Ноутбук MSI Thin GF63',
            'description': 'Игровой ноутбук с дискретной видеокартой и экраном с высокой частотой обновления.',
            'price': 79900, 'stock': 2,
            'specs': {'Диагональ экрана': '15.6"', 'Видеокарта': 'GeForce RTX 3050',
                      'Оперативная память': '16 ГБ', 'Накопитель': 'SSD 512 ГБ'},
        },
    ],
    'Оперативная память': [
        {
            'name': 'Оперативная память Kingston FURY Beast 16 ГБ DDR4',
            'description': 'Комплект из двух модулей по 8 ГБ для настольных компьютеров.',
            'price': 7200, 'stock': 15,
            'specs': {'Тип памяти': 'DDR4', 'Объём комплекта': '16 ГБ (2x8 ГБ)', 'Частота': '3200 МГц'},
        },
        {
            'name': 'Оперативная память Corsair Vengeance 32 ГБ DDR5',
            'description': 'Быстрая память DDR5 для современных платформ.',
            'price': 13900, 'stock': 6,
            'specs': {'Тип памяти': 'DDR5', 'Объём комплекта': '32 ГБ (2x16 ГБ)', 'Частота': '6000 МГц'},
        },
        {
            'name': 'Оперативная память Crucial 8 ГБ DDR4 SO-DIMM',
            'description': 'Модуль памяти для ноутбуков.',
            'price': 2300, 'stock': 12,
            'specs': {'Тип памяти': 'DDR4', 'Форм-фактор': 'SO-DIMM', 'Объём': '8 ГБ', 'Частота': '3200 МГц'},
        },
    ],
    'SSD-накопители': [
        {
            'name': 'SSD накопитель Samsung 980 500 ГБ',
            'description': 'Быстрый NVMe-накопитель для системного диска.',
            'price': 5400, 'stock': 14,
            'specs': {'Объём': '500 ГБ', 'Интерфейс': 'PCIe 3.0 NVMe', 'Форм-фактор': 'M.2 2280'},
        },
        {
            'name': 'SSD накопитель Kingston NV2 1 ТБ',
            'description': 'Ёмкий NVMe-накопитель для игр и рабочих файлов.',
            'price': 6900, 'stock': 9,
            'specs': {'Объём': '1 ТБ', 'Интерфейс': 'PCIe 4.0 NVMe', 'Форм-фактор': 'M.2 2280'},
        },
        {
            'name': 'SSD накопитель Crucial MX500 1 ТБ',
            'description': 'Надёжный SATA-накопитель для модернизации старых компьютеров.',
            'price': 8200, 'stock': 5,
            'specs': {'Объём': '1 ТБ', 'Интерфейс': 'SATA III', 'Форм-фактор': '2.5"'},
        },
    ],
}


class Command(BaseCommand):
    """Команда: python manage.py seed_demo
    Заполняет базу демонстрационными данными. Повторный запуск безопасен."""
    help = 'Заполняет базу демонстрационными категориями, товарами и характеристиками'

    def add_arguments(self, parser):
        # Необязательный флаг: python manage.py seed_demo --clear
        parser.add_argument('--clear', action='store_true',
                            help='Перед заполнением удалить ВСЕ категории и товары')

    @transaction.atomic  # всё или ничего: при ошибке изменения откатятся
    def handle(self, *args, **options):
        if options['clear']:
            Category.objects.all().delete()  # товары и характеристики удалятся каскадом
            self.stdout.write(self.style.WARNING('Старые данные удалены.'))

        created_products = 0
        for category_name, items in DEMO_DATA.items():
            # get_or_create: находит категорию или создаёт её, если такой нет
            category, _ = Category.objects.get_or_create(name=category_name)
            for item in items:
                product, created = Product.objects.get_or_create(
                    category=category,
                    name=item['name'],
                    defaults={
                        'description': item['description'],
                        'price': item['price'],
                        'stock': item['stock'],
                    },
                )
                if created:  # характеристики добавляем только новому товару
                    created_products += 1
                    Specification.objects.bulk_create([
                        Specification(product=product, name=name, value=value)
                        for name, value in item['specs'].items()
                    ])

        self.stdout.write(self.style.SUCCESS(
            f'Готово. Добавлено товаров: {created_products}. '
            f'Всего в базе: {Product.objects.count()}.'
        ))