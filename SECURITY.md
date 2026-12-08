# Política de Segurança — sql-performance-lab

## Versões suportadas

| Versão | Suporte |
|--------|---------|
| 0.1.x  | ✅       |

## Como reportar

- Canal: `security@loja01.example` (fictício).
- Recebimento confirmado em até **2 dias úteis**; correção crítica em **7 dias**.
- Disclosure coordenada em **90 dias**.
- Não abra issue pública com detalhe explorável.

## Modelo de ameaças (STRIDE)

| Ameaça | Cenário | Controle | Onde está |
|---|---|---|---|
| Spoofing | Conexão com banco usando credencial de outro serviço | Credencial só por ambiente; usuário de leitura para relatórios | `config.py` |
| Tampering | Alteração do dataset/bench para maquiar número | Dataset determinístico por seed; benchmark versionado | `infrastructure/dataset.py`, `bench/` |
| Repudiation | Não se sabe quem exportou um relatório | Log de execução da CLI com usuário e comando | `interfaces/cli.py` |
| Information disclosure | Exportar `name`, `email`, `cpf` completos | Mascaramento por coluna na saída | `domain/privacy.py` |
| DoS | Consulta sem `LIMIT` varrendo 50k linhas | `--limit` com teto e consultas com `LIMIT` | `application/analytics.py` |
| Elevation | Usuário de relatório executar `DELETE`/`UPDATE` | Usuário de banco read-only para relatórios | operação (documentado) |

## Controles implementados

- [x] SQL 100% parametrizado — `application/analytics.py`, `infrastructure/database.py`
- [x] Mascaramento de e-mail e nome — `domain/privacy.py`
- [x] CPF nunca projetado nas consultas de relatório — `application/analytics.py`
- [x] `--limit` com default e consultas com `LIMIT` — `interfaces/cli.py`
- [x] Dataset sintético determinístico — `infrastructure/dataset.py`
- [x] `.env` fora do versionamento; `.env.example` sem segredo — `.gitignore`
- [x] `bandit` e `pip-audit` no CI — `.github/workflows/ci.yml`

## Dados tratados

| Dado | Classificação | Onde | Observação |
|---|---|---|---|
| Nome, e-mail, CPF | Pessoal | `customers` | Sintéticos; mascarados na saída |
| Pedidos e valores | Interno | `orders`, `order_items` | Agregados nos relatórios |
| Pagamentos | Interno | `payments` | Estorno excluído da receita |

## Limites conhecidos

- Não há autenticação na CLI: o controle de acesso é do ambiente/banco.
- SQLite local não reproduz o planejador do PostgreSQL; os planos em `results.md`
  mostram a direção, não um SLA.
- Não há criptografia em repouso no arquivo SQLite local.

## Verificação local

```bash
pip install -e ".[dev]"
ruff check .
mypy src
bandit -r src -ll
pytest
```
