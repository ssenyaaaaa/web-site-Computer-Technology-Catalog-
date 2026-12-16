from django import forms

from .models import Product

from django.core.files.uploadedfile import UploadedFile

MAX_IMAGE_SIZE = 2 * 1024 * 1024  # максимум 2 МБ


class ProductForm(forms.ModelForm):
    """Форма создания и редактирования товара.
    ModelForm сама строит поля по модели Product и умеет сохранять объект в БД."""

    class Meta:
        model = Product
        fields = ['category', 'name', 'description', 'price', 'stock', 'image']
        # widgets: задаём CSS-класс и подсказки для полей
        widgets = {
            'category': forms.Select(attrs={'class': 'form__control'}),
            'name': forms.TextInput(attrs={'class': 'form__control', 'placeholder': 'Например: Видеокарта MSI RTX 3050'}),
            'description': forms.Textarea(attrs={'class': 'form__control', 'rows': 5}),
            'price': forms.NumberInput(attrs={'class': 'form__control', 'step': '0.01'}),
            'stock': forms.NumberInput(attrs={'class': 'form__control'}),
            'image': forms.ClearableFileInput(attrs={'class': 'form__control', 'accept': 'image/*'}),
        }

    # --- Валидация отдельных полей: методы clean_<имя поля> ---
    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if len(name) < 3:
            raise forms.ValidationError('Название должно содержать не менее 3 символов.')
        return name

    def clean_price(self):
        price = self.cleaned_data['price']
        if price <= 0:
            raise forms.ValidationError('Цена должна быть больше нуля.')
        return price

    def clean_stock(self):
        stock = self.cleaned_data['stock']
        if stock > 100000:
            raise forms.ValidationError('Слишком большое количество на складе.')
        return stock

    # --- Валидация нескольких полей сразу: метод clean ---
    def clean(self):
        cleaned = super().clean()
        name = cleaned.get('name')
        category = cleaned.get('category')
        if name and category:
            siblings = Product.objects.filter(category=category)
            if self.instance.pk:  # при редактировании исключаем сам товар
                siblings = siblings.exclude(pk=self.instance.pk)
            # Сравниваем в Python через casefold(): SQLite не умеет iexact для кириллицы
            existing = {n.casefold() for n in siblings.values_list('name', flat=True)}
            if name.casefold() in existing:
                self.add_error('name', 'Такое устройство уже есть в этой категории.')
        return cleaned
    
    def clean_image(self):
        image = self.cleaned_data.get('image')
        # размер проверяем только у только что загруженного файла
        if isinstance(image, UploadedFile) and image.size > MAX_IMAGE_SIZE:
            raise forms.ValidationError('Размер изображения не должен превышать 2 МБ.')
        return image