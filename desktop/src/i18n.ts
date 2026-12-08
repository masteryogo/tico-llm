import { RoutingMode } from "./api";

export type Locale = "pt-BR" | "en";

export function readInitialLocale(): Locale {
  try {
    const saved = localStorage.getItem("tico-lang");
    if (saved === "en" || saved === "pt-BR") return saved;
  } catch {
    // Storage access can fail in restricted webviews
  }
  return "pt-BR";
}

export interface StarterItem {
  label: string;
  prompt: string;
  tag: string;
  enableDocs?: boolean;
}

export interface UiCopy {
  /** Headline per shell bootstrap failure; the shell supplies the detail text. */
  bootstrap: {
    port_in_use: string;
    remote_unreachable: string;
    not_installed: string;
    startup_failed: string;
  };
  nav: {
    ariaLabel: string;
    chat: string;
    models: string;
    rag: string;
    providers: string;
  };
  history: {
    title: string;
    newBtn: string;
    defaultTitle: string;
    empty: string;
    deleteAria: (title: string) => string;
    deleteTitle: string;
  };
  meter: {
    ariaLabel: string;
    title: string;
    noReading: string;
    activeGb: (gb: string) => string;
    plannedGb: (gb: string) => string;
    ceiling: (safe: string, total: string) => string;
    trackTitle: (safe: string, total: string) => string;
    stoppedServer: string;
    inMemory: string;
    stopped: string;
    preparing: string;
    unload: string;
    load: (modelId: string) => string;
    localFallbackName: string;
  };
  topbar: {
    routeGroupAria: string;
    modes: Record<RoutingMode, string>;
    consultDocs: (count: number) => string;
    switchToLight: string;
    switchToDark: string;
    lightTitle: string;
    darkTitle: string;
    switchLangTitle: string;
  };
  providersMap: Record<string, string>;
  connectingEngine: string;
  errors: {
    daemonOffline: (url: string) => string;
    retry: string;
  };
  briefing: {
    heading: string;
    connected: (cpu: string, safeGb: string) => string;
    disconnected: string;
    starters: (modeLabel: string, docCount: number) => StarterItem[];
  };
  chat: {
    fallback429: string;
    waitingFirstToken: string;
    codeFallback: string;
    copy: string;
    copied: string;
    sourcesConsulted: (count: number) => string;
    excerpt: (idx: number) => string;
    hybridMethod: string;
    bm25Method: string;
  };
  composer: {
    placeholder: string;
    ragEmptyHint: string;
    shortcutHint: string;
    sending: string;
    send: string;
  };
  modelsView: {
    title: string;
    subtitle: (safeGb: string) => string;
    colModel: string;
    colPlan: string;
    colDiag: string;
    colAction: string;
    recommended: string;
    gpuFull: string;
    gpuLayers: (n: number) => string;
    safe: string;
    swapRisk: string;
    estimated: (gb: string) => string;
    embeddingsReady: string;
    onDemand: string;
    unloadShort: string;
    loadInMemory: string;
    downloadAndLoad: string;
    catalogNotes: Record<string, string>;
  };
  ragView: {
    title: string;
    subtitle: string;
    ingestHeading: string;
    ingestDesc: string;
    ingestPlaceholder: string;
    ingestBtn: string;
    ingestedFeedback: (count: number) => string;
    searchHeading: string;
    searchPlaceholder: string;
    searchBtn: string;
    noteHeading: string;
    noteDesc: string;
    noteTitlePlaceholder: string;
    noteBodyPlaceholder: string;
    saveNoteBtn: string;
    noteSavedFeedback: string;
    colDoc: string;
    colChunks: string;
    colSource: string;
    colAction: string;
    emptyDocs: string;
    removeBtn: string;
  };
  providersView: {
    title: string;
    subtitle: string;
    colEngine: string;
    colModel: string;
    colState: string;
    cooldown: (sec: string) => string;
    available: string;
    stopped: string;
    unavailable: string;
    noKey: string;
    keysHeading: string;
    keysDesc: string;
    configured: string;
    notConfigured: string;
    openrouterLabel: string;
    saveKeysBtn: string;
    keysSavedFeedback: string;
  };
}

export const MESSAGES: Record<Locale, UiCopy> = {
  "pt-BR": {
    bootstrap: {
      port_in_use: "A porta esperada está ocupada por outro serviço",
      remote_unreachable: "O servidor remoto não respondeu",
      not_installed: "Tico não foi encontrado nesta máquina",
      startup_failed: "O servidor local não ficou pronto",
    },
    nav: {
      ariaLabel: "Seções principais",
      chat: "Conversa",
      models: "Modelos locais",
      rag: "Documentos",
      providers: "Provedores",
    },
    history: {
      title: "Histórico",
      newBtn: "Nova conversa",
      defaultTitle: "Nova conversa",
      empty: "Nenhuma conversa salva ainda.",
      deleteAria: (t) => `Excluir conversa ${t}`,
      deleteTitle: "Excluir conversa",
    },
    meter: {
      ariaLabel: "Medidor de memória anti-swap",
      title: "Memória anti-swap",
      noReading: "sem leitura",
      activeGb: (gb) => `${gb} GB ativos`,
      plannedGb: (gb) => `${gb} GB previstos`,
      ceiling: (safe, total) => `teto ${safe} / ${total} GB`,
      trackTitle: (safe, total) =>
        `Orçamento seguro: ${safe} GB de ${total} GB totais (faixa hachurada reservada ao sistema operacional)`,
      stoppedServer: "llama-server parado",
      inMemory: "em memória",
      stopped: "parado",
      preparing: "Preparando motor local...",
      unload: "Descarregar da memória",
      load: (id) => `Carregar ${id}`,
      localFallbackName: "modelo local",
    },
    topbar: {
      routeGroupAria: "Modo de roteamento",
      modes: {
        local: "Offline local",
        auto: "Automático",
        cloud_free: "Nuvem gratuita",
      },
      consultDocs: (n) => `Consultar documentos (${n})`,
      switchToLight: "Ativar tema claro",
      switchToDark: "Ativar tema escuro",
      lightTitle: "Tema claro",
      darkTitle: "Tema escuro",
      switchLangTitle: "Alternar idioma (Português / English)",
    },
    providersMap: {
      local: "Motor local",
      groq: "Groq",
      gemini: "Google Gemini",
      openrouter: "OpenRouter",
    },
    connectingEngine: "Conectando ao motor",
    errors: {
      daemonOffline: (url) =>
        `O serviço local não respondeu em ${url}. Inicie o servidor com "tico serve" no terminal.`,
      retry: "Tentar novamente",
    },
    briefing: {
      heading:
        "Execução local dimensionada para a memória disponível, com contingência transparente.",
      connected: (cpu, safeGb) =>
        `Esta máquina (${cpu}) mantém ${safeGb} GB livres de risco de swap. Cada resposta informa qual motor processou o pedido e o tempo gasto.`,
      disconnected:
        "Conecte o servidor local para inspecionar o orçamento de memória desta máquina e iniciar uma conversa.",
      starters: (modeLabel, docCount) => [
        {
          label: "Como a quantização do KV cache evita swap em contextos longos?",
          prompt:
            "Explique de forma objetiva como a quantização do KV cache evita paginação em disco durante contextos longos.",
          tag: modeLabel,
        },
        {
          label: "Gerar exemplo de busca local com SQLite FTS5 e BM25 em Python",
          prompt:
            "Escreva uma função em Python sem dependências externas para buscar trechos relevantes com SQLite FTS5 e ranking BM25.",
          tag: "código",
        },
        {
          label: `Resumir documentos indexados com citação dos trechos (${docCount} no índice)`,
          prompt:
            "Resuma os pontos principais dos meus documentos locais e cite os trechos usados.",
          tag: "RAG local",
          enableDocs: true,
        },
      ],
    },
    chat: {
      fallback429: "Contingência após limite 429",
      waitingFirstToken: "Aguardando primeiro token...",
      codeFallback: "código",
      copy: "Copiar",
      copied: "Copiado",
      sourcesConsulted: (n) => `Fontes locais consultadas (${n})`,
      excerpt: (idx) => `trecho ${idx}`,
      hybridMethod: "BM25 + vetorial",
      bm25Method: "BM25",
    },
    composer: {
      placeholder: "Escreva sua pergunta...",
      ragEmptyHint:
        "Consulta ativa sem documentos no índice — adicione arquivos na aba Documentos.",
      shortcutHint: "Enter para enviar, Shift+Enter para nova linha",
      sending: "Gerando...",
      send: "Enviar",
    },
    modelsView: {
      title: "Catálogo de modelos locais (GGUF)",
      subtitle: (safeGb) =>
        `Dimensionados automaticamente para o orçamento seguro de ${safeGb} GB desta máquina, ajustando janela de contexto e quantização do KV cache antes da execução.`,
      colModel: "Modelo",
      colPlan: "Plano de execução",
      colDiag: "Diagnóstico",
      colAction: "Ação",
      recommended: "Recomendado",
      gpuFull: "GPU total",
      gpuLayers: (n) => `${n} cam. GPU`,
      safe: "Seguro",
      swapRisk: "Risco de swap",
      estimated: (gb) => `est. ${gb} GB`,
      embeddingsReady: "Embeddings prontos",
      onDemand: "Sob demanda",
      unloadShort: "Descarregar",
      loadInMemory: "Carregar na memória",
      downloadAndLoad: "Baixar e carregar",
      catalogNotes: {},
    },
    ragView: {
      title: "Base de documentos locais",
      subtitle:
        "Indexação em SQLite FTS5 com ranking BM25 em disco local, sem enviar seus arquivos completos nem exigir PyTorch na memória.",
      ingestHeading: "Indexar arquivo ou pasta",
      ingestDesc:
        "Suporta Markdown, texto, código-fonte e PDFs (quando pypdf estiver instalado).",
      ingestPlaceholder: "Ex: C:\\Users\\voce\\Documentos\\notas",
      ingestBtn: "Indexar caminho",
      ingestedFeedback: (n) => `Caminho indexado (${n} arquivo(s)).`,
      searchHeading: "Testar busca BM25",
      searchPlaceholder: "Termos para testar a recuperação...",
      searchBtn: "Buscar",
      noteHeading: "Salvar nota rápida",
      noteDesc: "Cole trechos técnicos, atas ou referências direto no índice SQLite.",
      noteTitlePlaceholder: "Título da nota",
      noteBodyPlaceholder: "Conteúdo da nota...",
      saveNoteBtn: "Salvar nota",
      noteSavedFeedback: "Nota salva no índice local.",
      colDoc: "Documento",
      colChunks: "Trechos",
      colSource: "Origem",
      colAction: "Ação",
      emptyDocs: "Nenhum documento indexado. Adicione um caminho ou salve uma nota acima.",
      removeBtn: "Remover",
    },
    providersView: {
      title: "Roteamento híbrido e provedores gratuitos",
      subtitle:
        "Nos modos Automático e Nuvem gratuita, o roteador alterna entre Groq, Google Gemini e OpenRouter ao receber erro 429, caindo para o motor local se ficar offline.",
      colEngine: "Motor",
      colModel: "Modelo ativo",
      colState: "Estado",
      cooldown: (sec) => `Em pausa (${sec}s)`,
      available: "Disponível",
      stopped: "Parado",
      unavailable: "Indisponível",
      noKey: "Sem chave",
      keysHeading: "Chaves de API gratuitas",
      keysDesc:
        "Armazenadas localmente em ~/.tico/config.json. Campos deixados em branco mantêm a chave já salva.",
      configured: "configurada",
      notConfigured: "não configurada",
      openrouterLabel: "OpenRouter (modelos :free)",
      saveKeysBtn: "Salvar chaves",
      keysSavedFeedback: "Chaves salvas.",
    },
  },

  en: {
    bootstrap: {
      port_in_use: "Another service is using the expected port",
      remote_unreachable: "The remote server did not respond",
      not_installed: "Tico was not found on this machine",
      startup_failed: "The local server never became ready",
    },
    nav: {
      ariaLabel: "Main sections",
      chat: "Chat",
      models: "Local models",
      rag: "Documents",
      providers: "Providers",
    },
    history: {
      title: "History",
      newBtn: "New chat",
      defaultTitle: "New chat",
      empty: "No saved conversations yet.",
      deleteAria: (t) => `Delete conversation ${t}`,
      deleteTitle: "Delete conversation",
    },
    meter: {
      ariaLabel: "Swap-safe memory gauge",
      title: "Swap-safe memory",
      noReading: "no telemetry",
      activeGb: (gb) => `${gb} GB active`,
      plannedGb: (gb) => `${gb} GB planned`,
      ceiling: (safe, total) => `cap ${safe} / ${total} GB`,
      trackTitle: (safe, total) =>
        `Safe budget: ${safe} GB of ${total} GB total RAM (hatched zone reserved for the operating system)`,
      stoppedServer: "llama-server stopped",
      inMemory: "in memory",
      stopped: "stopped",
      preparing: "Starting local engine...",
      unload: "Unload from memory",
      load: (id) => `Load ${id}`,
      localFallbackName: "local model",
    },
    topbar: {
      routeGroupAria: "Routing mode",
      modes: {
        local: "Offline local",
        auto: "Automatic",
        cloud_free: "Free cloud",
      },
      consultDocs: (n) => `Search documents (${n})`,
      switchToLight: "Switch to light theme",
      switchToDark: "Switch to dark theme",
      lightTitle: "Light theme",
      darkTitle: "Dark theme",
      switchLangTitle: "Switch language (Português / English)",
    },
    providersMap: {
      local: "Local engine",
      groq: "Groq",
      gemini: "Google Gemini",
      openrouter: "OpenRouter",
    },
    connectingEngine: "Connecting to engine",
    errors: {
      daemonOffline: (url) =>
        `Local daemon did not respond at ${url}. Start it with "tico serve" in your terminal.`,
      retry: "Retry",
    },
    briefing: {
      heading:
        "Local inference sized for your available memory, with transparent cloud fallback.",
      connected: (cpu, safeGb) =>
        `This machine (${cpu}) keeps ${safeGb} GB of swap-safe headroom. Every reply shows which engine processed the request and its response time.`,
      disconnected:
        "Connect the local daemon to inspect this machine's memory budget and start a conversation.",
      starters: (modeLabel, docCount) => [
        {
          label: "How does KV cache quantization prevent disk swap on long contexts?",
          prompt:
            "Explain concisely how KV cache quantization prevents disk paging and swap thrashing during long-context inference.",
          tag: modeLabel,
        },
        {
          label: "Write a dependency-free Python function for SQLite FTS5 BM25 search",
          prompt:
            "Write a clean Python function with no external dependencies to retrieve relevant text chunks using SQLite FTS5 and BM25 ranking.",
          tag: "code",
        },
        {
          label: `Summarize indexed local documents with excerpt citations (${docCount} indexed)`,
          prompt:
            "Summarize the key points from my indexed local documents and cite the excerpts used.",
          tag: "Local RAG",
          enableDocs: true,
        },
      ],
    },
    chat: {
      fallback429: "Fallback after 429 limit",
      waitingFirstToken: "Waiting for first token...",
      codeFallback: "code",
      copy: "Copy",
      copied: "Copied",
      sourcesConsulted: (n) => `Local sources consulted (${n})`,
      excerpt: (idx) => `chunk ${idx}`,
      hybridMethod: "BM25 + vector",
      bm25Method: "BM25",
    },
    composer: {
      placeholder: "Ask a question...",
      ragEmptyHint:
        "Document search is enabled with an empty index — add files in the Documents tab.",
      shortcutHint: "Enter to send, Shift+Enter for new line",
      sending: "Generating...",
      send: "Send",
    },
    modelsView: {
      title: "Local model catalog (GGUF)",
      subtitle: (safeGb) =>
        `Automatically sized for this machine's ${safeGb} GB swap-safe budget, tuning context window and KV cache quantization before launch.`,
      colModel: "Model",
      colPlan: "Execution plan",
      colDiag: "Memory fit",
      colAction: "Action",
      recommended: "Recommended",
      gpuFull: "Full GPU",
      gpuLayers: (n) => `${n} GPU layers`,
      safe: "Swap-safe",
      swapRisk: "Swap risk",
      estimated: (gb) => `est. ${gb} GB`,
      embeddingsReady: "Embeddings ready",
      onDemand: "On demand",
      unloadShort: "Unload",
      loadInMemory: "Load in memory",
      downloadAndLoad: "Download & load",
      catalogNotes: {
        "llama3.2-1b-q4": "Ultra-lightweight for 4 GB RAM PCs with a browser open.",
        "qwen2.5-1.5b-q4": "Strong multilingual instruction following on 4 GB RAM PCs.",
        "qwen2.5-3b-q4": "Best quality-to-speed balance for 8 GB RAM laptops.",
        "gemma3-4b-q4": "Sharp writing and instruction following for 8 GB RAM or 4-6 GB GPUs.",
        "qwen2.5-7b-q4": "Sweet-spot general model for 16 GB RAM or 6-8 GB VRAM GPUs.",
        "qwen2.5-coder-7b-q4": "Specialized coding model for 16 GB RAM or 8 GB VRAM GPUs.",
        "qwen2.5-14b-q4": "High capability for 24-32 GB RAM or 12-16 GB VRAM GPUs.",
        "qwen2.5-32b-q4": "Frontier-class local reasoning for 32-48+ GB RAM or 24 GB VRAM.",
        "nomic-embed-text-v1.5-q8":
          "Lightweight embeddings (~150 MB) for hybrid semantic search in local RAG.",
      },
    },
    ragView: {
      title: "Local document knowledge base",
      subtitle:
        "Indexed locally in SQLite FTS5 with BM25 ranking — no full-file cloud uploads and no PyTorch memory overhead.",
      ingestHeading: "Index file or folder",
      ingestDesc: "Supports Markdown, plain text, source code, and PDFs (when pypdf is installed).",
      ingestPlaceholder: "e.g. C:\\Users\\you\\Documents\\notes",
      ingestBtn: "Index path",
      ingestedFeedback: (n) => `Path indexed (${n} file(s)).`,
      searchHeading: "Test BM25 retrieval",
      searchPlaceholder: "Keywords to test local search...",
      searchBtn: "Search",
      noteHeading: "Save quick note",
      noteDesc: "Paste technical snippets, meeting notes, or references into SQLite.",
      noteTitlePlaceholder: "Note title",
      noteBodyPlaceholder: "Note content...",
      saveNoteBtn: "Save note",
      noteSavedFeedback: "Note saved to local index.",
      colDoc: "Document",
      colChunks: "Chunks",
      colSource: "Source",
      colAction: "Action",
      emptyDocs: "No indexed documents yet. Add a path or save a quick note above.",
      removeBtn: "Remove",
    },
    providersView: {
      title: "Hybrid routing & free cloud providers",
      subtitle:
        "In Automatic and Free cloud modes, the router rotates across Groq, Google Gemini, and OpenRouter on HTTP 429, falling back to your local engine offline.",
      colEngine: "Engine",
      colModel: "Active model",
      colState: "Status",
      cooldown: (sec) => `Cooldown (${sec}s)`,
      available: "Available",
      stopped: "Stopped",
      unavailable: "Unavailable",
      noKey: "No key",
      keysHeading: "Free cloud API keys",
      keysDesc:
        "Stored locally in ~/.tico/config.json. Blank fields keep your existing saved key.",
      configured: "configured",
      notConfigured: "not configured",
      openrouterLabel: "OpenRouter (:free models)",
      saveKeysBtn: "Save keys",
      keysSavedFeedback: "Keys saved.",
    },
  },
};
