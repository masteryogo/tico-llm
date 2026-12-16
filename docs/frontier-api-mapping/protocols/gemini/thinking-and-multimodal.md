# Google Gemini — Thinking, `thoughtSignature` e Multimodalidade Nativa

**Fontes oficiais:** `schemas/official/gemini/content.proto` e `generative_service.proto` (`googleapis` commit `33303189`), `google-genai` (`v3.9.0`).

---

## 1. Thinking (`thinkingConfig`, `thought`, `thoughtSignature`)

Configurado dentro de `generationConfig.thinkingConfig`:
- **`includeThoughts`** (`bool`): Solicita que partes de resumo de pensamento sejam retornadas em `candidates[].content.parts[]` marcadas com `"thought": true`.
- **`thinkingBudget`** (`int`, Gemini 2.5): Teto de tokens de pensamento (`0` desabilita onde suportado). Pode retornar `INVALID_ARGUMENT` em gerações mais novas (Gemini 3/4).
- **`thinkingLevel`** (`MINIMAL | LOW | MEDIUM | HIGH`, Gemini 3/4): Preset de profundidade de raciocínio.

### Regra crítica: `thoughtSignature` (campo 13 de `Part` em `content.proto`)
- Representado como `bytes` no `.proto` → string base64 opaca (`thoughtSignature`) no REST JSON.
- Carrega o estado criptografado/opaco de raciocínio do modelo associado àquela parte (texto ou `functionCall`).
- **Obrigatório em multi-turn / function calling (Gemini 3/4):** Ao reenviar o histórico no turno seguinte após um `functionCall` (ou conversa multi-turn com thinking), o cliente **DEVE preservar exatamente** o `thoughtSignature` nos `parts` do turno `model`. Omiti-lo causa `400 INVALID_ARGUMENT`.
- **Contabilização de tokens:** `usageMetadata.thoughtsTokenCount` reporta os tokens gastos em raciocínio separadamente de `candidatesTokenCount`; ambos compõem `totalTokenCount`.

---

## 2. Multimodalidade Nativa (Imagem, Áudio, Vídeo, PDF)

O Gemini aceita mídia heterogênea diretamente em `contents[].parts[]` por dois mecanismos:
1. **`inlineData`** (`Blob`): `{"mimeType": "image/png", "data": "<base64>"}` — indicado para payloads pequenos (< 20 MB no request total).
2. **`fileData`** (`FileData`): `{"mimeType": "video/mp4", "fileUri": "https://generativelanguage.googleapis.com/v1beta/files/..."}` — via **Files API** (upload resumable para arquivos grandes: vídeos, áudios longos, PDFs grandes; retenção de 48h).

### Metadados específicos de Vídeo (`Part.videoMetadata`)
Definido em `content.proto` (field 14):
- `startOffset` / `endOffset`: duração protobuf (ex.: `"10s"`, `"125.5s"`) para recortar janela temporal do vídeo.
- `fps`: taxa de amostragem de frames customizada pelo cliente.

### Context Caching Explícito (`cachedContents`)
- Recurso separado criado via `POST /v1beta/cachedContents` com `ttl` ou `expireTime` (`cache_service.proto`).
- Referenciado em `generateContent` pelo campo `cachedContent: "cachedContents/<id>"`.
- `usageMetadata.cachedContentTokenCount` reporta os tokens servidos do cache (subconjunto de `promptTokenCount`).
