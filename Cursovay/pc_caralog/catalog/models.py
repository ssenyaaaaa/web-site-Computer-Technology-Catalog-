from django.db import models
from django.utils import timezone  # НОВОЕ


# НОВОЕ: абстрактная базовая модель (НАСЛЕДОВАНИЕ).
# Таблицу в БД не создаёт, а только передаёт поля дочерним классам.
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(default=timezone.now, editable=False,
                                      verbose_name="Дата создания")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Дата изменения")

    class Meta:
        abstract = True  # модель абстрактная


# Модель Категории (например: Ноутбуки, Видеокарты, Процессоры)
class Category(TimeStampedModel):  # НОВОЕ: наследуемся от базы
    name = models.CharField(max_length=100, verbose_name="Название категории")

    def __str__(self):
        return self.name


# Модель Товара / Устройства
class Product(TimeStampedModel):  # НОВОЕ: наследуемся от базы
    category = models.ForeignKey(Category, on_delete=models.CASCADE, verbose_name="Категория")
    name = models.CharField(max_length=150, verbose_name="Название устройства")
    description = models.TextField(verbose_name="Характеристики и описание")
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Цена (сом)")
    stock = models.PositiveIntegerField(verbose_name="Количество на складе")
    image = models.ImageField(upload_to='products/', blank=True, null=True,
                              verbose_name="Изображение")  # файлы попадут в media/products/

    def __str__(self):
        return self.name

    # НОВОЕ: инкапсуляция, логика хранится в модели, а не в шаблоне
    @property
    def is_available(self):
        """Есть ли товар на складе."""
        return self.stock > 0

    @property
    def price_display(self):
        """Цена с пробелом-разделителем тысяч: 27 999 сом."""
        return f"{self.price:,.0f}".replace(",", " ") + " сом"


# НОВОЕ: третий класс, характеристики устройства
class Specification(TimeStampedModel):
    """Одна характеристика: «Объём памяти» → «8 ГБ»."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE,
                                related_name="specifications",  # product.specifications.all()
                                verbose_name="Устройство")
    name = models.CharField(max_length=100, verbose_name="Характеристика")
    value = models.CharField(max_length=200, verbose_name="Значение")

    class Meta:
        verbose_name = "Характеристика"
        verbose_name_plural = "Характеристики"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name}: {self.value}"