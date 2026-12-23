from django.conf import settings
from django.db import models


class Posto(models.Model):
    codthp = models.IntegerField(default=1, verbose_name='Tipo de hierarquia')
    estpos = models.IntegerField(default=3, verbose_name='Estrutura de postos')
    revhie = models.IntegerField(default=1, verbose_name='Revisão da hierarquia')

    pospos = models.CharField(
        max_length=90,
        verbose_name='Código da posição'
    )

    postra = models.CharField(
        max_length=24,
        verbose_name='Código do posto Senior'
    )

    idepos = models.IntegerField(
        verbose_name='Nível hierárquico'
    )

    descricao = models.CharField(
        max_length=200,
        verbose_name='Descrição do posto',
        blank=True,
        default=''
    )

    descricao_completa = models.CharField(
        max_length=150,
        verbose_name='Descrição complementar do posto',
        blank=True,
        default=''
    )

    superior = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='subpostos',
        verbose_name='Posto superior'
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name='Última atualização'
    )

    class Meta:
        verbose_name = 'Posto'
        verbose_name_plural = 'Postos'
        ordering = ['pospos']
        constraints = [
            models.UniqueConstraint(
                fields=['codthp', 'estpos', 'revhie', 'postra'],
                name='uq_posto_hierarquia'
            ),
            models.UniqueConstraint(
                fields=['codthp', 'estpos', 'revhie', 'pospos'],
                name='uq_posicao_hierarquia'
            ),
        ]
        indexes = [
            models.Index(fields=['idepos']),
            models.Index(fields=['pospos']),
        ]

    def __str__(self):
        return f'{self.pospos} - {self.descricao}'


class Colaborador(models.Model):
    TIPO_COLABORADOR = [
        (1, 'Próprio'),
        (2, 'Terceiro'),
    ]

    numemp = models.IntegerField(verbose_name='Empresa Senior')
    tipcol = models.IntegerField(
        choices=TIPO_COLABORADOR,
        verbose_name='Tipo de colaborador'
    )
    numcad = models.IntegerField(verbose_name='Matrícula')

    codusu = models.IntegerField(
        null=True,
        blank=True,
        db_index=True,
        verbose_name='Código de usuário Senior (r034usu)'
    )

    nome = models.CharField(
        max_length=200,
        verbose_name='Nome do colaborador'
    )

    situacao = models.IntegerField(
        null=True,
        blank=True,
        verbose_name='Situação funcional'
    )

    posto = models.ForeignKey(
        Posto,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='colaboradores',
        verbose_name='Posto ocupado'
    )

    foto = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name='Caminho da fotografia'
    )

    foto_plataforma = models.TextField(
        blank=True,
        default='',
        verbose_name='URL temporária da fotografia na plataforma'
    )

    foto_plataforma_expira_em = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Expiração da URL da plataforma'
    )

    sincronizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name='Última sincronização'
    )

    class Meta:
        verbose_name = 'Colaborador'
        verbose_name_plural = 'Colaboradores'
        ordering = ['nome']
        constraints = [
            models.UniqueConstraint(
                fields=['numemp', 'tipcol', 'numcad'],
                name='uq_colaborador_senior'
            ),
        ]
        indexes = [
            models.Index(fields=['nome']),
            models.Index(fields=['situacao']),
        ]

    def __str__(self):
        return f'{self.nome} ({self.numcad})'

    @property
    def tipo_vinculo(self):
        return dict(self.TIPO_COLABORADOR).get(self.tipcol, 'Não informado')

    @property
    def foto_banco_url(self):
        foto_db = (self.foto or '').strip()
        if not foto_db:
            return ''
        if foto_db.startswith(('http://', 'https://', '/')):
            return foto_db
        media_url = (settings.MEDIA_URL or '/media/').rstrip('/')
        return f'{media_url}/{foto_db.lstrip("/")}'

    @property
    def foto_plataforma_valida(self):
        url = (
            getattr(self, '_foto_plataforma_runtime', '')
            or self.foto_plataforma
            or ''
        ).strip()
        if not url:
            return ''

        from django.utils import timezone
        exp = getattr(self, '_foto_plataforma_expira_runtime', None) or self.foto_plataforma_expira_em
        if exp is not None and exp <= timezone.now():
            return ''
        return url

    @property
    def foto_url(self):
        if self.foto_banco_url:
            return self.foto_banco_url
        return self.foto_plataforma_valida

    @property
    def foto_origem(self):
        if self.foto_banco_url:
            return 'banco'
        if self.foto_plataforma_valida:
            return 'plataforma'
        return 'sem_foto'