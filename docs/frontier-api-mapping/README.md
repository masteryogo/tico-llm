# Frontier AI API Mapping & Specification Research

Catálogo técnico de referência das APIs públicas dos principais laboratórios de IA frontier (**OpenAI**, **Anthropic**, **Google DeepMind / Gemini** e **Qwen / Alibaba Cloud Model Studio — DashScope**), estruturado para leitura humana (engenheiros Python/backend) e consumo automatizado por agentes de programação e suítes de testes de contrato.

> **Escopo:** Pesquisa técnica, preservação de contratos oficiais, derivação rastreável de schemas, exemplos executáveis, fixtures de conformidade, testes offline de contrato e análise semântica comparativa. **Nenhuma funcionalidade do produto `tico-llm` é implementada ou modificada aqui.**

---

## Como usar este catálogo

### 1. Para engenheiros implementando adapters
1. Comece pelo perfil do laboratório em `laboratories/<lab>.md` para entender autenticação, versionamento, limites e família de modelos.
2. Consulte os contratos detalhados por protocolo em `protocols/<lab>/`.
3. Use `schemas/official/<lab>/` como fonte canônica (imutável) e `schemas/derived/<lab>/` (JSON Schema Draft 2020-12 + Pydantic v2) para validação programática e geração de tipos.
4. Consulte `comparisons/` antes de projetar abstrações internas — especialmente `comparisons/semantic-differences.md` para não forçar equivalências artificiais nem perder dados críticos (ex.: `thoughtSignature`, `signature`/`redacted_thinking`, `reasoning_content`).

### 2. Para agentes de programação / LLMs locais
- Todos os schemas derivados em `schemas/derived/<lab>/*.schema.json` são auto-contidos, modulares (um arquivo por endpoint/domínio) e carregam bloco `x-source-metadata` com rastreabilidade completa.
- Todas as fixtures em `fixtures/` são JSON/SSE sintéticos, sem credenciais reais, com metadados de `provider`, `protocol`, `endpoint`, `protocol_version` e `scenario`.
- A suíte de validação em `tests/` roda 100% offline usando o `.venv` do repositório.

### 3. Executar a suíte de validação e contratos

```powershell
.\.venv\Scripts\pytest.exe docs/frontier-api-mapping/tests -v
```

---

## Mapa de diretórios

```text
docs/frontier-api-mapping/
├── README.md
├── laboratories/                # Visão consolidada por laboratório (auth, endpoints, modelos, limites)
│   ├── openai.md
│   ├── anthropic.md
│   ├── gemini.md
│   └── qwen.md
├── protocols/                   # Especificações aprofundadas por protocolo/subdomínio
│   ├── openai/
│   ├── anthropic/
│   ├── gemini/
│   └── qwen/
├── schemas/
│   ├── official/                # Arquivos oficiais preservados sem modificação + MANIFEST.json
│   │   ├── openai/
│   │   ├── anthropic/
│   │   ├── gemini/
│   │   └── qwen/
│   └── derived/                 # JSON Schema 2020-12 + modelos Pydantic v2 com x-source-metadata
│       ├── openai/
│       ├── anthropic/
│       ├── gemini/
│       └── qwen/
├── examples/                    # Exemplos executáveis (JSON, HTTP, cURL, Python tipado)
│   ├── openai/
│   ├── anthropic/
│   ├── gemini/
│   └── qwen/
├── fixtures/                    # Payloads reutilizáveis (válidos, inválidos, mínimos, completos, SSE)
│   ├── requests/
│   ├── responses/
│   ├── streaming/
│   ├── errors/
│   └── multimodal/
├── tests/                       # Testes automatizados offline (pytest + jsonschema + pydantic)
│   ├── schema_validation/
│   ├── contract/
│   └── compatibility/
├── comparisons/                 # Matrizes comparativas e análise de normalização semântica
│   ├── endpoint-matrix.md
│   ├── schema-comparison.md
│   ├── capabilities-matrix.md
│   ├── streaming-comparison.md
│   ├── multimodal-comparison.md
│   └── semantic-differences.md
└── references/
    ├── sources.md               # Registro rastreável de todas as fontes oficiais consultadas
    └── versions.md              # Versões de API, commits/tags de SDKs e depreciações
```

---

## Princípios de rigor e rastreabilidade

- **Oficial vs. Derivado:** Arquivos em `schemas/official/` são cópias fiéis dos repositórios oficiais (com commit SHA, URL e licença em `MANIFEST.json`). Arquivos em `schemas/derived/` declaram explicitamente `"nature": "derived"` e documentam limitações conhecidas.
- **Sem equivalências artificiais:** Compatibilidade OpenAI (ex.: DashScope `/compatible-mode/v1` ou Gemini OpenAI compatibility layer) é documentada separadamente das APIs nativas, com lista explícita de desvios e extensões (`extra_body`, `reasoning_content`, etc.).
- **Sem credenciais reais:** Todos os exemplos e fixtures utilizam placeholders sintéticos (`sk-test-placeholder`, `YOUR_API_KEY`, etc.).
- **Data de referência da coleta:** `2026-12-15` (UTC-3).
