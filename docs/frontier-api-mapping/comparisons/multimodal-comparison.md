# Comparação de Representação Multimodal

| Modalidade | OpenAI (Chat / Responses) | Anthropic (Messages) | Google Gemini (`v1beta`) | Qwen (DashScope Native / Compat) |
| :--- | :--- | :--- | :--- | :--- |
| **Imagem (Inline Base64)** | `{"type": "image_url", "image_url": {"url": "data:image/png;base64,...", "detail": "high"}}` (Chat) ou `{"type": "input_image", "image_url": "..."}` (Responses) | `{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "..."}}` | `{"inlineData": {"mimeType": "image/png", "data": "..."}}` | Native: `{"image": "data:image/png;base64,..."}`; Compat: `image_url` |
| **Imagem (URL externa)** | Suportado diretamente em `image_url.url` | `{"type": "image", "source": {"type": "url", "url": "https://..."}}` | **Não aceita URL HTTP arbitrária em `fileData`** (exige Files API URI ou Cloud Storage URI no Vertex) | Suportado em `image` / `image_url` |
| **Imagem (File ID)** | `file_id` em `input_image` (Responses) | `source: {"type": "file", "file_id": "..."}` (beta Files API) | `{"fileData": {"mimeType": "...", "fileUri": "https://.../files/..."}}` | `oss://` / Files API |
| **Controle de resolução / custo** | `detail: "low" | "high" | "auto"` | Automático (redimensionamento interno) | `mediaResolution` em `GenerationConfig` | `min_pixels` / `max_pixels` em Qwen-VL |
| **PDF / Documentos** | `{"type": "file", "file": {"file_data" | "file_id", "filename"}}` | `{"type": "document", "source": {"type": "base64"|"url"|"file", "media_type": "application/pdf", ...}, "citations": {"enabled": true}}` | `inlineData` ou `fileData` com `mimeType: "application/pdf"` | Upload via Files API (`qwen-long`) ou extração |
| **Áudio Input** | `{"type": "input_audio", "input_audio": {"data": "<b64>", "format": "wav"|"mp3"}}` (modelos áudio) | **Não suportado** | `inlineData` ou `fileData` (`audio/mp3`, `audio/wav`, `audio/ogg`, etc.) | `{"audio": "..."}` (`qwen-audio` / `qwen-omni`) |
| **Vídeo Input** | **Não suportado diretamente em chat** (extrair frames) | **Não suportado** | **Nativo** via `inlineData`/`fileData` + **`videoMetadata`** (`startOffset`, `endOffset`, `fps`) | Suportado em `qwen-vl` / `qwen-omni` (`video` URL ou lista de frames + `fps`) |
| **Referência de conteúdo / Citações** | `annotations` em `output_text` (Responses) | `citations[]` em `TextBlock` (página PDF, intervalo de caracteres) | `citationMetadata` e `groundingMetadata` em `Candidate` | Metadados de busca quando `enable_search: true` |

---

## Perdas na Conversão Multimodal

- **Gemini `videoMetadata` → OpenAI/Anthropic:** Sem equivalente; exige decodificar o vídeo fora do protocolo (ex.: `ffmpeg` na janela `[startOffset, endOffset]` a `fps` frames/s) e enviar como sequência de imagens, perdendo a faixa de áudio nativa do vídeo.
- **Anthropic `document` com `citations` → OpenAI/Local:** Citações estruturadas por página/offset de caractere não são reproduzidas automaticamente sem um pipeline de chunking + grounding próprio.
- **OpenAI `image_url` remoto → Gemini REST:** Gemini `fileData.fileUri` exige upload prévio via Files API (ou download pelo adapter e conversão para `inlineData` base64).
