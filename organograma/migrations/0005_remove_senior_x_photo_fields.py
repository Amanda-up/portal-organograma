from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("organograma", "0004_colaborador_codusu_colaborador_foto_plataforma_and_more"),
    ]

    operations = [
        migrations.RemoveField(model_name="colaborador", name="codusu"),
        migrations.RemoveField(model_name="colaborador", name="foto_plataforma"),
        migrations.RemoveField(model_name="colaborador", name="foto_plataforma_expira_em"),
    ]
