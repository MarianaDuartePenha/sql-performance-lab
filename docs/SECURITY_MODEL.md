# Modelo de Segurança — sql-performance-lab

## Classificação dos dados

| Coluna | Classificação | Uso no relatório | Controle |
|---|---|---|---|
| `customers.name` | Pessoal | clientes sem compra | `mask_name` → `C***` |
| `customers.email` | Pessoal | clientes sem compra | `mask_email` → `c***@dominio` |
| `customers.cpf` | Pessoal sensível | **não projetado** | nunca selecionado |
| `orders.*`, `order_items.*` | Interno | agregados | sem PII |
| `payments.amount` | Interno | receita | estorno excluído |

## Fluxo de exportação seguro

```
CLI ──► analytics.py (SELECT sem cpf)
     ──► dataclass (CustomerRow já mascarado)
     ──► tabela/JSON na tela
     ──► (opcional) CSV: apenas colunas mascaradas
```

Regra: **nenhuma consulta de relatório projeta `cpf`**. Se um dia precisar, a coluna
passa por `mask_cpf` e o acesso exige aprovação registrada.

## Fronteiras de confiança

- Entrada: argumentos da CLI (validados por `argparse`/`Settings`).
- Banco: fonte de verdade; o usuário de relatório deve ser **read-only**.
- Saída: dado pessoal mascarado; CSV tratado como documento sensível.

## Controles

| Controle | Arquivo |
|---|---|
| SQL parametrizado | `infrastructure/database.py` |
| Mascaramento de PII | `domain/privacy.py` |
| Limite de linhas | `application/analytics.py`, `interfaces/cli.py` |
| Dataset sintético | `infrastructure/dataset.py` |
| Config por ambiente | `config.py` |
| Análise estática/auditoria | `.github/workflows/ci.yml` |

## Limitações

- A CLI não autentica usuários; o controle é do host/banco.
- Sem criptografia em repouso no SQLite local.
- Sem rate limit: a CLI é ferramenta interna, não endpoint público.
