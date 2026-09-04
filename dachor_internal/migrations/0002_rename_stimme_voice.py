from django.db import migrations, models


class Migration(migrations.Migration):
    """
    Give the voice field a python name again.

    It was declared with name="Stimme" instead of verbose_name="Stimme", which
    sets the field's own name rather than its label, so both the attribute and
    the column ended up called "Stimme" and Profile.voice never existed.

    RenameField is used deliberately: makemigrations cannot infer a rename
    without being asked interactively and would otherwise drop and re-add the
    column, discarding every member's voice.
    """

    dependencies = [
        ('dachor_internal', '0001_initial'),
        # dachor_internal.0001 only creates migration state; the table itself is
        # created in dachor_website and renamed to dachor_internal_profile here.
        # Without this, a fresh database can schedule the rename below before the
        # table exists.
        ('dachor_website', '0003_move_profile'),
    ]

    operations = [
        migrations.RenameField(
                model_name='profile',
                old_name='Stimme',
                new_name='voice',
        ),
        migrations.AlterField(
                model_name='profile',
                name='voice',
                field=models.CharField(
                        choices=[('S', 'Sopran'), ('A', 'Alt'), ('T', 'Tenor'), ('B', 'Bass')],
                        max_length=1,
                        verbose_name='Stimme',
                ),
        ),
    ]
