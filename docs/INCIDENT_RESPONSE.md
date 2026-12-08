# Resposta a Incidentes — sql-performance-lab

Plano para **vazamento de dados pessoais por exportação de relatório** (nome, e-mail e
CPF de clientes do `loja_01`). S1 = PII exposta fora do ambiente; S2 = provável;
S3 = acesso indevido sem confirmação de cópia; S4 = tentativa bloqueada.

## 1. Detecção

Sinais:

- Arquivo `clientes_sem_compra_*.csv` com coluna `email` ou `cpf` **sem máscara**.
- Download de relatório por usuário sem o papel `relatorios:export`.
- Volume anormal de execuções da CLI em horário atípico.
- Alerta de DLP ao enviar CSV com padrão de e-mail/CPF para fora da rede.

Consulta de auditoria (tabela de execuções):

```sql
SELECT executed_at, executed_by, command, output_path, row_count
FROM report_runs
WHERE output_path ILIKE '%.csv'
  AND (columns LIKE '%cpf%' OR columns LIKE '%email%')
ORDER BY executed_at DESC;
```

Verificação local do arquivo:

```bash
grep -nE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|[^,]+@[^,]+' clientes_sem_compra.csv | head
```

## 2. Contenção (primeiros 15 minutos)

1. Revogar o token/credencial que executou a exportação e desativar o usuário.
2. Mover o arquivo para quarentena com hash:
   ```bash
   sha256sum clientes_sem_compra.csv > evidence.sha256
   mv clientes_sem_compra.csv /quarentena/$(date +%s).csv
   ```
3. Bloquear o canal de saída (e-mail/DLP) e apagar cópias em lixeira compartilhada.
4. Revogar links de compartilhamento (Drive/OneDrive) do arquivo.

## 3. Erradicação e recuperação

- Corrigir a consulta para **não projetar `cpf`** e mascarar `name`/`email`
  (`domain/privacy.py`).
- Adicionar teste de regressão: relatório não contém `@` completo nem padrão de CPF.
- Reemitir credenciais, revisar papéis e ativar usuário read-only para relatórios.
- Reprocessar a auditoria para identificar todos que baixaram o arquivo.

## 4. Evidências e forense

- Preservar o CSV original (hash SHA-256), logs da CLI, histórico do shell e registro
  de e-mail/DLP. Trabalhar sempre em cópia.
- Registrar quem coletou, quando e de onde.

## 5. Notificação (LGPD art. 48)

CPF + e-mail + nome = dado pessoal com risco relevante (fraude/engenharia social).
Comunicar ANPD e titulares em até 3 dias úteis, com: dados afetados, número de titulares,
medidas adotadas, risco e canal do DPO.

## 6. Comunicação

> Assunto: Comunicado sobre incidente de segurança — loja_01
>
> Prezado(a) cliente, em 07/12/2026 um relatório interno com dados cadastrais foi
> exportado indevidamente. Podem ter sido expostos nome, e-mail e CPF. Não solicitamos
> senha, código ou pagamento por e-mail. O arquivo foi recolhido, acessos revogados e o
> relatório passou a mascarar os dados. Dúvidas: privacidade@loja01.example. DPO:
> dpo@loja01.example.

## 7. Pós-incidente

- RCA em 5 dias; ações com dono e prazo.
- Métricas: MTTD, MTTR, titulares afetados, recorrência.
- Ação estrutural: exportação só com colunas mascaradas e aprovação registrada.

## 8. Exemplo narrado (loja_01)

**T+0 — detecção.** O DLP alerta envio de `clientes_sem_compra_2026-12-07.csv` para um
e-mail pessoal. O arquivo tem 12.480 linhas e as colunas `name`, `email` e `cpf`
completas.

**T+6min — contenção.** A credencial do analista é revogada, o link de compartilhamento
é removido e o arquivo é movido para quarentena com hash
`9f2c…a71` registrado no checklist de evidências. O destinatário confirma exclusão.

**T+40min — escopo.** A auditoria mostra que o arquivo foi aberto 3 vezes e baixado
1 vez. Nenhum outro relatório saiu sem máscara. Afetados: 12.480 clientes.

**T+2h — correção.** `customers_without_purchase` deixa de projetar `cpf`; `name` e
`email` passam por `mask_name`/`mask_email`. Um teste novo verifica que a saída não
contém `@` completo nem o padrão `\d{3}\.\d{3}\.\d{3}-\d{2}`.

**T+1 dia — notificação.** ANPD e 12.480 titulares são comunicados com o texto do §6.

**T+5 dias — RCA.** Causa raiz: a consulta original foi escrita para depuração e
projetava todas as colunas; não havia teste sobre o conteúdo do CSV. Ação: todo relatório
tem contrato de colunas e teste de não-exposição de PII.
