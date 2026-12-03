import re

from django import forms

from .models import DeliveryZone, Order

NEPAL_MOBILE = re.compile(r"^(?:\+?977)?(9[678]\d{8})$")


class CheckoutForm(forms.ModelForm):
    delivery_zone = forms.ModelChoiceField(
        queryset=DeliveryZone.objects.none(), empty_label=None, widget=forms.RadioSelect, label="Delivery",
    )

    class Meta:
        model = Order
        fields = ["full_name", "phone", "province", "city", "address", "landmark", "delivery_zone"]
        labels = {
            "full_name": "Full name",
            "phone": "Mobile number",
            "city": "City / municipality",
            "address": "Street, tole, house number",
            "landmark": "Nearby landmark (optional)",
        }
        widgets = {
            "phone": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "98XXXXXXXX", "autocomplete": "tel"}),
            "full_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "city": forms.TextInput(attrs={"placeholder": "e.g. Lalitpur"}),
            "address": forms.TextInput(attrs={"placeholder": "e.g. Jhamsikhel, House 12", "autocomplete": "street-address"}),
            "landmark": forms.TextInput(attrs={"placeholder": "e.g. opposite Bhat-Bhateni"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        zones = DeliveryZone.objects.filter(is_active=True)
        self.fields["delivery_zone"].queryset = zones
        self.fields["delivery_zone"].label_from_instance = self.zone_label
        if zones and not self.is_bound:
            self.initial.setdefault("delivery_zone", zones[0].pk)
        self.fields["province"].required = True
        self.fields["city"].required = True
        self.fields["province"].choices = [("", "Choose a province")] + Order.PROVINCES

    @staticmethod
    def zone_label(zone):
        from .templatetags.money import npr

        estimate = f", {zone.estimate}" if zone.estimate else ""
        return f"{zone.name}: {npr(zone.fee)}{estimate}"

    def clean_phone(self):
        digits = re.sub(r"[\s\-()]", "", self.cleaned_data["phone"])
        match = NEPAL_MOBILE.match(digits)
        if not match:
            raise forms.ValidationError("Enter a 10-digit Nepali mobile number, like 98XXXXXXXX.")
        return match.group(1)
