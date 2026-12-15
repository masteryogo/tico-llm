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
  /** Headline per shell bootstrap failure. */
  bootstrap: {
    port_in_use: string;
    remote_unreachable: string;
    not_installed: string;
    startup_failed: string;
  };
  /**
   * What to do about each bootstrap failure. The Rust shell also sends a
   * `detail`, but it is written in English and cannot be translated there, so
   * it showed up as an English sentence inside a Portuguese panel. These are
   * the strings the user reads; the shell's own text is kept for diagnosis.
   */
  bootstrapFix: {
    port_in_use: string;
    remote_unreachable: string;
    not_installed: string;
    startup_failed: string;
  };
  bootstrapRetry: string;
  /**
   * What each daemon error code means to a person. The daemon's own message is
   * English by design (see tico_llm/core/errors.py), so the code is what gets
   * translated; an unknown code falls back to that message.
   */
  daemonError: {
    tico_error: string;
    runtime_not_ready: string;
    binary_not_found: string;
    model_not_found: string;
    model_not_downloaded: string;
    model_in_use: string;
  };
  nav: {
    ariaLabel: string;
    chat: string;
    models: string;
    rag: string;
    providers: string;
    collapse: string;
    expand: string;
    //: The footer rows. "Models on disk" carries the figure the user actually
    //: wants from that screen - how much of the drive this product is using -
    //: so the destination states its own cost before being opened.
    modelsOnDisk: string;
    diskSize: (gb: string) => string;
    /** The DevDocs library, a footer row so it is reachable with none installed. */
    referenceDocs: string;
    docsetCount: (sets: number) => string;
    settings: string;
    backToChat: string;
  };
  history: {
    title: string;
    newBtn: string;
    defaultTitle: string;
    empty: string;
    deleteAria: (title: string) => string;
    deleteTitle: string;
    confirmTitle: string;
    confirmBody: (title: string) => string;
    confirmCount: (n: number) => string;
    confirmIrreversible: string;
    confirmDelete: string;
    confirmCancel: string;
    deleteAllAria: string;
    deleteAllTitle: string;
    confirmDeleteAllTitle: string;
    confirmDeleteAllBody: (n: number) => string;
  };
  meter: {
    ariaLabel: string;
    title: string;
    noReading: string;
    activeGb: (gb: string) => string;
    plannedGb: (gb: string) => string;
    ceiling: (safe: string, total: string) => string;
    //: The top-bar reading: used against the safe cap, no label - the
    //: gauge icon beside it says what the pair means.
    chip: (used: string, cap: string) => string;
    trackTitle: (safe: string, total: string) => string;
    stoppedServer: string;
    inMemory: string;
    stopped: string;
    preparing: string;
    unload: string;
    load: (modelId: string) => string;
    localFallbackName: string;
    overWarning: string;
    tightWarning: string;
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
  settings: {
    title: string;
    close: string;
    //: The two choices that rewrite the next answer: where it is computed
    //: and whether the user's own documents are read before answering.
    answers: string;
    answersNote: string;
    route: string;
    //: The memory reading, beside the engines it measures.
    memory: string;
    appearance: string;
    theme: string;
    language: string;
    tools: string;
    toolsNote: string;
    toolsOn: string;
    toolsOff: string;
    toolsActiveTitle: string;
    fsRootsTitle: string;
    fsRootsNote: string;
    fsRootsEmpty: string;
    fsRootPlaceholder: string;
    fsRootAdd: string;
    fsRootBrowse: string;
    fsRootPickTitle: string;
    fsRootAddLabel: string;
    fsRootRemove: string;
    fsRootRemoveLabel: (root: string) => string;
    toolsLoading: string;
    toolsEmpty: string;
    toolsLoadError: string;
    toolsProviderError: (provider: string, reason: string) => string;
    toolsModelUnsupported: (model: string) => string;
    toolPermission: { allow: string; ask: string; deny: string };
    toolPermissionLabel: (tool: string) => string;
    toolSaveError: string;
    /** Display text for built-in tools, by registry name. The backend
     *  description is written for the model (English) and stays the fallback
     *  for tools this app does not know, such as MCP servers'. */
    toolDescriptions: Record<string, string>;
  };
  toolRun: {
    none: string;
    ran: string;
    denied: string;
    failed: string;
    received: (keys: string) => string;
    approvalTitle: string;
    approvalBody: (tool: string) => string;
    reason: string;
    allow: string;
    deny: string;
  };
  modelPicker: {
    ariaLabel: string;
    noModel: string;
    heading: string;
    onDisk: (gb: string) => string;
    //: Says the size BEFORE the click, because choosing a model that is not
    //: on disk starts the download rather than offering it.
    willDownload: (gb: string) => string;
    loadingTitle: string;
    loadingDownloading: (model: string) => string;
    loadingMemory: (model: string) => string;
    loadingHint: string;
    noToolsTitle: string;
    noToolsBody: (model: string) => string;
    noToolsOk: string;
  };
  errors: {
    daemonOffline: (url: string) => string;
    retry: string;
  };
  briefing: {
    heading: string;
    starters: (modeLabel: string) => StarterItem[];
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
  files: {
    title: string;
    docsets: (n: number) => string;
    manage: string;
    empty: string;
  };
  context: {
    consulted: string;
    andMore: (count: number) => string;
  };
  composer: {
    placeholder: string;
    ragEmptyHint: string;
    shortcutHint: string;
    sending: string;
    send: string;
    stop: string;
    stopHint: string;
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
    installed: (size: string) => string;
    deleteModel: string;
    confirmDelete: (size: string) => string;
    cancelDelete: string;
    deleteHint: string;
    more: string;
    loaded: string;
    catalogNotes: Record<string, string>;
  };
  ragView: {
    title: string;
    subtitle: string;
    ownHeading: string;
    ownDesc: string;
    ingestHeading: string;
    ingestDesc: string;
    ingestPlaceholder: string;
    ingestBtn: string;
    ingesting: string;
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
    docsetsElsewhere: (pages: number, sets: number) => string;
    docsetsOpenBtn: string;
  };
  docsView: {
    title: string;
    subtitle: string;
  };
  docsets: {
    heading: string;
    desc: string;
    onlineOnly: string;
    searchPlaceholder: string;
    loadBtn: string;
    loading: string;
    offlineTitle: string;
    offlineDesc: string;
    staleTitle: string;
    staleDesc: string;
    retryBtn: string;
    installBtn: string;
    installedTag: string;
    tooLargeTag: string;
    removeBtn: string;
    noResults: (query: string) => string;
    resultCount: (shown: number, total: number) => string;
    installedHeading: (n: number) => string;
    installedEmpty: string;
    pagesCount: (n: number) => string;
    downloading: (done: string, total: string) => string;
    indexing: (done: number, total: number) => string;
    jobDone: (slug: string) => string;
    jobError: string;
    cancelBtn: string;
    busyNote: string;
    sizeMb: (mb: string) => string;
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
    enterKey: (engine: string) => string;
    keyDialogTitle: (engine: string) => string;
    keyStoredNote: string;
    configured: string;
    notConfigured: string;
    saveKeyBtn: string;
    cancelBtn: string;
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
    bootstrapFix: {
      port_in_use:
        "Outro programa ocupa a porta 8000. Feche-o, ou rode `tico serve --port 8001`.",
      remote_unreachable:
        "Nenhum daemon respondeu nesse endereço, e um daemon remoto não pode ser " +
        "iniciado daqui. Inicie-o naquela máquina primeiro.",
      not_installed:
        "Nem `tico` nem `python` foram encontrados no PATH. Instale com " +
        "`pipx install tico-llm` e reabra o aplicativo.",
      startup_failed:
        "O daemon foi iniciado mas não ficou pronto a tempo. Se um download " +
        "estiver em andamento, aguarde e tente de novo; rode `tico serve` " +
        "em um terminal para ver o motivo.",
    },
    bootstrapRetry: "Tentar novamente",
    daemonError: {
      tico_error: "Algo deu errado no servidor local.",
      runtime_not_ready:
        "O motor local ainda não está pronto. Se um modelo estiver sendo " +
        "baixado, espere terminar.",
      binary_not_found:
        "O llama-server não foi encontrado. Rode `tico setup` para baixá-lo.",
      model_not_found: "Esse modelo não existe no catálogo.",
      model_not_downloaded:
        "Esse modelo ainda não foi baixado. Use `tico pull` ou escolha outro " +
        "em Modelos locais.",
      model_in_use:
        "Esse modelo está carregado ou sendo baixado. Descarregue-o antes de excluir.",
    },
    nav: {
      ariaLabel: "Seções principais",
      chat: "Conversa",
      models: "Modelos locais",
      rag: "Documentos",
      providers: "Provedores",
      collapse: "Recolher barra lateral",
      expand: "Expandir barra lateral",
      modelsOnDisk: "Modelos em disco",
      diskSize: (gb) => `${gb} GB`,
      referenceDocs: "Documentação de referência",
      docsetCount: (sets) => (sets === 1 ? "1 conjunto" : `${sets} conjuntos`),
      settings: "Configurações",
      backToChat: "Voltar à conversa",
    },
    history: {
      title: "Histórico",
      newBtn: "Nova conversa",
      defaultTitle: "Nova conversa",
      empty: "Nenhuma conversa salva ainda.",
      deleteAria: (t) => `Excluir conversa ${t}`,
      deleteTitle: "Excluir conversa",
      confirmTitle: "Excluir conversa?",
      confirmBody: (t) => `“${t}” será removida do histórico.`,
      confirmCount: (n) =>
        n === 1 ? "1 mensagem será apagada." : `${n} mensagens serão apagadas.`,
      confirmIrreversible: "Esta ação não pode ser desfeita.",
      confirmDelete: "Excluir",
      confirmCancel: "Cancelar",
      deleteAllAria: "Apagar todas as conversas",
      deleteAllTitle: "Apagar todas",
      confirmDeleteAllTitle: "Apagar todas as conversas?",
      confirmDeleteAllBody: (n) =>
        n === 1
          ? "1 conversa será removida do histórico."
          : `Todas as ${n} conversas serão removidas do histórico.`,
    },
    meter: {
      ariaLabel: "Medidor de memória anti-swap",
      title: "Memória anti-swap",
      noReading: "sem leitura",
      activeGb: (gb) => `${gb} GB ativos`,
      plannedGb: (gb) => `${gb} GB previstos`,
      ceiling: (safe, total) => `teto ${safe} / ${total} GB`,
      chip: (used, cap) => `${used} / ${cap} GB`,
      trackTitle: (safe, total) =>
        `Orçamento seguro: ${safe} GB de ${total} GB totais (faixa hachurada reservada ao sistema operacional)`,
      stoppedServer: "llama-server parado",
      inMemory: "em memória",
      stopped: "parado",
      preparing: "Preparando motor local...",
      unload: "Descarregar da memória",
      load: (id) => `Carregar ${id}`,
      localFallbackName: "modelo local",
      overWarning: "Não cabe no orçamento seguro — o sistema vai usar swap.",
      tightWarning: "Cabe, mas sem folga para a janela de contexto crescer.",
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
      local: "Tico",
      groq: "Groq",
      gemini: "Google Gemini",
      openrouter: "OpenRouter",
    },
    connectingEngine: "Conectando ao motor",
    settings: {
      title: "Configurações",
      close: "Fechar configurações",
      answers: "Respostas",
      answersNote:
        "Onde a resposta é calculada e o que o modelo lê antes de responder.",
      route: "Origem da resposta",
      memory: "Memória em uso",
      appearance: "Aparência",
      theme: "Tema",
      language: "Idioma",
      tools: "Ferramentas",
      toolsNote:
        "Deixe o modelo usar ferramentas locais (arquivos, Git, docs) sob permissão.",
      toolsOn: "Ativadas",
      toolsOff: "Desativadas",
      toolsActiveTitle: "Ferramentas ativas",
      fsRootsTitle: "Pastas acessíveis",
      fsRootsNote:
        "As ferramentas de arquivo e de Git só existem dentro das pastas listadas aqui. " +
        "Sem nenhuma pasta, o modelo não lê disco algum.",
      fsRootsEmpty: "Nenhuma pasta liberada — as ferramentas de arquivo e Git estão fora do ar.",
      fsRootPlaceholder: "C:\\Users\\você\\projetos\\meu-projeto",
      fsRootAdd: "Adicionar",
      fsRootBrowse: "Procurar…",
      fsRootPickTitle: "Escolha a pasta que o modelo pode ler",
      fsRootAddLabel: "Caminho da pasta a liberar",
      fsRootRemove: "Remover",
      fsRootRemoveLabel: (root: string) => `Remover a pasta ${root}`,
      toolsLoading: "Carregando ferramentas...",
      toolsEmpty: "Nenhuma ferramenta disponível.",
      toolsLoadError: "Não foi possível listar as ferramentas.",
      toolsProviderError: (provider, reason) => `${provider}: ${reason}`,
      toolsModelUnsupported: (model) =>
        `${model} não sabe chamar ferramentas: ele ignora a lista acima e responde de memória. Troque para um modelo com suporte a ferramentas.`,
      toolPermission: { allow: "Permitir", ask: "Perguntar", deny: "Bloquear" },
      toolPermissionLabel: (tool) => `Permissão de ${tool}`,
      toolSaveError: "Não foi possível salvar a permissão.",
      toolDescriptions: {
        "tico-rag_search":
          "Busca nos seus documentos locais trechos relevantes para uma pergunta e mostra de qual fonte vieram.",
        "tico-search_docs":
          "Busca na documentação offline de linguagens e frameworks (DevDocs) uma API, função ou conceito.",
        "tico-read_file":
          "Lê o conteúdo de um arquivo de texto, apenas dentro das pastas acessíveis.",
        "tico-list_directory":
          "Lista os arquivos e subpastas de um diretório, apenas dentro das pastas acessíveis.",
        "tico-find_file":
          "Procura um arquivo pelo nome nas pastas acessíveis, sem precisar do caminho completo.",
        "tico-git_status":
          "Mostra a branch atual e quais arquivos do repositório estão modificados ou fora do controle de versão. Só lê.",
        "tico-git_log":
          "Lista os commits recentes do repositório, do mais novo para o mais antigo. Só lê.",
        "tico-git_diff":
          "Mostra em formato de diff o que foi alterado e ainda não entrou em um commit. Só lê.",
      },
    },
    toolRun: {
      none: "nenhuma ferramenta usada",
      ran: "usou",
      denied: "negada",
      failed: "falhou",
      received: (keys) => `recebeu ${keys}`,
      approvalTitle: "Permitir ferramenta?",
      approvalBody: (tool) => `O modelo quer executar ${tool}.`,
      reason: "Motivo",
      allow: "Permitir",
      deny: "Negar",
    },
    modelPicker: {
      ariaLabel: "Modelo local ativo",
      noModel: "Nenhum modelo",
      heading: "Modelos locais",
      onDisk: (gb) => `${gb} GB em disco`,
      willDownload: (gb) => `baixar ${gb} GB`,
      loadingTitle: "Carregando modelo",
      loadingDownloading: (model) => `Baixando ${model}...`,
      loadingMemory: (model) => `Carregando ${model} na memória...`,
      loadingHint:
        "Isso pode levar alguns instantes dependendo do tamanho do modelo e da memória disponível.",
      noToolsTitle: "Modelo sem suporte a ferramentas",
      noToolsBody: (model) =>
        `O modelo ${model} não declara suporte a ferramentas (tools) no template de chat. Ele responderá apenas com o que já sabe, sem ler arquivos ou executar comandos.`,
      noToolsOk: "Entendi",
    },
    errors: {
      daemonOffline: (url) =>
        `O serviço local não respondeu em ${url}. Inicie o servidor com "tico serve" no terminal.`,
      retry: "Tentar novamente",
    },
    briefing: {
      heading: "Como posso ajudar?",
      starters: (modeLabel) => [
        {
          label: "Escrever uma resposta educada a um e-mail difícil",
          prompt:
            "Me ajude a escrever uma resposta educada e firme a um e-mail que me deixou irritado.",
          tag: modeLabel,
        },
        {
          label: "Explicar um assunto complicado em linguagem simples",
          prompt:
            "Explique um conceito complicado com uma analogia do dia a dia, sem usar jargão.",
          tag: "explicar",
        },
        {
          label: "Resumir meus documentos e citar os trechos usados",
          prompt:
            "Resuma os pontos principais dos meus documentos e cite os trechos usados.",
          tag: "documentos",
          enableDocs: true,
        },
      ],
    },
    chat: {
      fallback429: "Contingência após limite 429",
      waitingFirstToken: "Aguardando resposta do Tico.",
      codeFallback: "código",
      copy: "Copiar",
      copied: "Copiado",
      sourcesConsulted: (n) => `Fontes locais consultadas (${n})`,
      excerpt: (idx) => `trecho ${idx}`,
      hybridMethod: "BM25 + vetorial",
      bm25Method: "BM25",
    },
    files: {
      title: "Seus documentos",
      docsets: (n) =>
        `+ ${n === 1 ? "1 conjunto" : `${n} conjuntos`} do DevDocs`,
      manage: "Gerenciar",
      empty: "Nenhum documento indexado ainda.",
    },
    context: {
      consulted: "Consultando seus documentos",
      andMore: (n) => `e mais ${n}`,
    },
    composer: {
      placeholder: "Escreva sua pergunta...",
      ragEmptyHint:
        "Consulta ativa sem documentos no índice — adicione arquivos na aba Documentos.",
      shortcutHint: "Enter para enviar, Shift+Enter para nova linha",
      sending: "Gerando...",
      send: "Enviar",
      stop: "Parar geração",
      stopHint: "Esc para parar a geração",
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
      installed: (size) => `Instalado · ${size}`,
      deleteModel: "Excluir",
      confirmDelete: (size) => `Excluir e liberar ${size}`,
      cancelDelete: "Cancelar",
      deleteHint: "Descarregue o modelo para poder excluí-lo.",
      more: "Mais",
      loaded: "Carregado",
      catalogNotes: {},
    },
    ragView: {
      title: "Seus documentos indexados",
      subtitle:
        "Indexação em SQLite FTS5 com ranking BM25 em disco local, sem enviar seus arquivos completos nem exigir PyTorch na memória.",
      ownHeading: "Documentos que você indexou",
      ownDesc:
        "Seus arquivos e notas. O modelo os consulta com a ferramenta rag_search — a documentação do DevDocs é um acervo separado, com página e busca próprias.",
      ingestHeading: "Indexar arquivo ou pasta",
      ingestDesc:
        "Suporta Markdown, texto, código-fonte e PDFs (quando pypdf estiver instalado).",
      ingestPlaceholder: "Ex: C:\\Users\\voce\\Documentos\\notas",
      ingestBtn: "Indexar caminho",
      ingesting: "Indexando...",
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
      emptyDocs:
        "Nenhum documento indexado. Adicione um caminho ou salve uma nota acima.",
      removeBtn: "Remover",
      docsetsElsewhere: (pages, sets) =>
        `Há mais ${pages.toLocaleString("pt-BR")} páginas em ${
          sets === 1 ? "1 conjunto" : `${sets} conjuntos`
        } do DevDocs, fora desta tabela e consultadas pela ferramenta search_docs.`,
      docsetsOpenBtn: "Abrir a documentação de referência",
    },
    docsView: {
      title: "Documentação de referência",
      subtitle:
        "Conjuntos do DevDocs baixados para o índice local. O modelo os consulta com a ferramenta search_docs — seus próprios arquivos ficam em “Seus documentos”, num acervo e numa busca separados.",
    },
    docsets: {
      heading: "Catálogo do DevDocs",
      desc: "Escolha conjuntos de documentação para baixar. Depois de indexados, funcionam offline, sem nova consulta à internet.",
      onlineOnly: "Requer internet",
      searchPlaceholder: "Buscar no catálogo (python, react, postgres...)",
      loadBtn: "Carregar catálogo",
      loading: "Carregando catálogo...",
      offlineTitle: "Catálogo indisponível",
      offlineDesc: "Não foi possível falar com devdocs.io. O que já está indexado continua funcionando offline.",
      staleTitle: "Serviço do Tico desatualizado",
      staleDesc: "O serviço em execução não conhece este recurso. Feche e reabra o Tico para carregar a versão nova.",
      retryBtn: "Tentar de novo",
      installBtn: "Indexar",
      installedTag: "Indexado",
      tooLargeTag: "Grande demais",
      removeBtn: "Remover",
      noResults: (q) => `Nenhum docset para “${q}”.`,
      resultCount: (shown, total) => `${shown} de ${total} docsets`,
      installedHeading: (n) =>
        n === 0 ? "Indexados nesta máquina" : `Indexados nesta máquina (${n})`,
      installedEmpty: "Nenhum conjunto de documentação indexado ainda.",
      pagesCount: (n) => (n === 1 ? "1 página" : `${n} páginas`),
      downloading: (done, total) => `Baixando ${done} de ${total} MB`,
      indexing: (done, total) => `Indexando ${done} de ${total} páginas`,
      jobDone: (slug) => `“${slug}” indexado e pronto para consulta offline.`,
      jobError: "Falha ao indexar",
      cancelBtn: "Cancelar",
      busyNote: "Uma indexação já está em andamento.",
      sizeMb: (mb) => `${mb} MB`,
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
      enterKey: (engine) => `Informar a chave de ${engine}`,
      keyDialogTitle: (engine) => `Chave do ${engine}`,
      keyStoredNote: "Fica salva só neste computador, em ~/.tico/config.json.",
      configured: "configurada",
      notConfigured: "não configurada",
      saveKeyBtn: "Salvar chave",
      cancelBtn: "Cancelar",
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
    bootstrapFix: {
      port_in_use:
        "Another program is using port 8000. Close it, or run `tico serve --port 8001`.",
      remote_unreachable:
        "No daemon answered at that address, and a remote daemon cannot be " +
        "started from here. Start it on that machine first.",
      not_installed:
        "Neither `tico` nor `python` was found on PATH. Install it with " +
        "`pipx install tico-llm` and reopen this app.",
      startup_failed:
        "The daemon started but did not become ready in time. If a download " +
        "is running, wait and try again; run `tico serve` in a terminal to " +
        "see why.",
    },
    bootstrapRetry: "Try again",
    daemonError: {
      tico_error: "Something went wrong in the local server.",
      runtime_not_ready:
        "The local engine is not ready yet. If a model is downloading, wait " +
        "for it to finish.",
      binary_not_found: "llama-server was not found. Run `tico setup` to fetch it.",
      model_not_found: "That model is not in the catalog.",
      model_not_downloaded:
        "That model has not been downloaded yet. Use `tico pull`, or pick " +
        "another one under Local models.",
      model_in_use:
        "That model is loaded or downloading. Unload it before deleting.",
    },
    nav: {
      ariaLabel: "Main sections",
      chat: "Chat",
      models: "Local models",
      rag: "Documents",
      providers: "Providers",
      collapse: "Collapse sidebar",
      expand: "Expand sidebar",
      modelsOnDisk: "Models on disk",
      diskSize: (gb) => `${gb} GB`,
      referenceDocs: "Reference documentation",
      docsetCount: (sets) => (sets === 1 ? "1 set" : `${sets} sets`),
      settings: "Settings",
      backToChat: "Back to the conversation",
    },
    history: {
      title: "History",
      newBtn: "New chat",
      defaultTitle: "New chat",
      empty: "No saved conversations yet.",
      deleteAria: (t) => `Delete conversation ${t}`,
      deleteTitle: "Delete conversation",
      confirmTitle: "Delete this conversation?",
      confirmBody: (t) => `“${t}” will be removed from the history.`,
      confirmCount: (n) =>
        n === 1 ? "1 message will be deleted." : `${n} messages will be deleted.`,
      confirmIrreversible: "This cannot be undone.",
      confirmDelete: "Delete",
      confirmCancel: "Cancel",
      deleteAllAria: "Delete all conversations",
      deleteAllTitle: "Delete all",
      confirmDeleteAllTitle: "Delete all conversations?",
      confirmDeleteAllBody: (n) =>
        n === 1
          ? "1 conversation will be removed from history."
          : `All ${n} conversations will be removed from history.`,
    },
    meter: {
      ariaLabel: "Swap-safe memory gauge",
      title: "Swap-safe memory",
      noReading: "no telemetry",
      activeGb: (gb) => `${gb} GB active`,
      plannedGb: (gb) => `${gb} GB planned`,
      ceiling: (safe, total) => `cap ${safe} / ${total} GB`,
      chip: (used, cap) => `${used} / ${cap} GB`,
      trackTitle: (safe, total) =>
        `Safe budget: ${safe} GB of ${total} GB total RAM (hatched zone reserved for the operating system)`,
      stoppedServer: "llama-server stopped",
      inMemory: "in memory",
      stopped: "stopped",
      preparing: "Starting local engine...",
      unload: "Unload from memory",
      load: (id) => `Load ${id}`,
      localFallbackName: "local model",
      overWarning: "Over the safe budget - the system will swap.",
      tightWarning: "Fits, with no room for the context window to grow.",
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
      local: "Tico",
      groq: "Groq",
      gemini: "Google Gemini",
      openrouter: "OpenRouter",
    },
    connectingEngine: "Connecting to engine",
    settings: {
      title: "Settings",
      close: "Close settings",
      answers: "Answers",
      answersNote:
        "Where the answer is computed, and what the model reads before answering.",
      route: "Answer source",
      memory: "Memory in use",
      appearance: "Appearance",
      theme: "Theme",
      language: "Language",
      tools: "Tools",
      toolsNote:
        "Let the model use local tools (files, Git, docs) under permission.",
      toolsOn: "On",
      toolsOff: "Off",
      toolsActiveTitle: "Active tools",
      fsRootsTitle: "Accessible folders",
      fsRootsNote:
        "File and Git tools exist only inside the folders listed here. " +
        "With no folder, the model reads no disk at all.",
      fsRootsEmpty: "No folder allowed — the file and Git tools are offline.",
      fsRootPlaceholder: "/home/you/projects/my-project",
      fsRootAdd: "Add",
      fsRootBrowse: "Browse…",
      fsRootPickTitle: "Choose the folder the model may read",
      fsRootAddLabel: "Path of the folder to allow",
      fsRootRemove: "Remove",
      fsRootRemoveLabel: (root: string) => `Remove the folder ${root}`,
      toolsLoading: "Loading tools...",
      toolsEmpty: "No tools available.",
      toolsLoadError: "Could not list the tools.",
      toolsProviderError: (provider, reason) => `${provider}: ${reason}`,
      toolsModelUnsupported: (model) =>
        `${model} cannot call tools: it ignores the list above and answers from memory. Switch to a model with tool support.`,
      toolPermission: { allow: "Allow", ask: "Ask", deny: "Block" },
      toolPermissionLabel: (tool) => `Permission for ${tool}`,
      toolSaveError: "Could not save the permission.",
      toolDescriptions: {
        "tico-rag_search":
          "Searches your local documents for passages relevant to a question and shows where they came from.",
        "tico-search_docs":
          "Searches offline language and framework documentation (DevDocs) for an API, function or concept.",
        "tico-read_file":
          "Reads the contents of a text file, only inside the accessible folders.",
        "tico-list_directory":
          "Lists the files and subfolders of a directory, only inside the accessible folders.",
        "tico-find_file":
          "Finds a file by name in the accessible folders, without needing the full path.",
        "tico-git_status":
          "Shows the current branch and which repository files are modified or untracked. Read-only.",
        "tico-git_log":
          "Lists the repository's recent commits, newest first. Read-only.",
        "tico-git_diff":
          "Shows, as a unified diff, what changed and has not been committed yet. Read-only.",
      },
    },
    toolRun: {
      none: "no tools used",
      ran: "ran",
      denied: "denied",
      failed: "failed",
      received: (keys) => `received ${keys}`,
      approvalTitle: "Allow tool?",
      approvalBody: (tool) => `The model wants to run ${tool}.`,
      reason: "Reason",
      allow: "Allow",
      deny: "Deny",
    },
    modelPicker: {
      ariaLabel: "Active local model",
      noModel: "No model",
      heading: "Local models",
      onDisk: (gb) => `${gb} GB on disk`,
      willDownload: (gb) => `download ${gb} GB`,
      loadingTitle: "Loading model",
      loadingDownloading: (model) => `Downloading ${model}...`,
      loadingMemory: (model) => `Loading ${model} into memory...`,
      loadingHint:
        "This may take a moment depending on model size and available memory.",
      noToolsTitle: "Model does not support tools",
      noToolsBody: (model) =>
        `${model} does not declare tool support in its chat template. It will answer from memory only, without reading files or running commands.`,
      noToolsOk: "Got it",
    },
    errors: {
      daemonOffline: (url) =>
        `Local daemon did not respond at ${url}. Start it with "tico serve" in your terminal.`,
      retry: "Retry",
    },
    briefing: {
      heading: "How can I help?",
      starters: (modeLabel) => [
        {
          label: "Write a polite reply to a difficult email",
          prompt: "Help me write a polite but firm reply to an email that made me angry.",
          tag: modeLabel,
        },
        {
          label: "Explain a complicated topic in plain language",
          prompt:
            "Explain a complicated concept using an everyday analogy, without jargon.",
          tag: "explain",
        },
        {
          label: "Summarize my documents and quote the passages used",
          prompt: "Summarize the key points of my documents and quote the passages used.",
          tag: "documents",
          enableDocs: true,
        },
      ],
    },
    chat: {
      fallback429: "Fallback after 429 limit",
      waitingFirstToken: "Waiting for Tico's response.",
      codeFallback: "code",
      copy: "Copy",
      copied: "Copied",
      sourcesConsulted: (n) => `Local sources consulted (${n})`,
      excerpt: (idx) => `chunk ${idx}`,
      hybridMethod: "BM25 + vector",
      bm25Method: "BM25",
    },
    files: {
      title: "Your documents",
      docsets: (n) => `+ ${n === 1 ? "1 DevDocs set" : `${n} DevDocs sets`}`,
      manage: "Manage",
      empty: "No documents indexed yet.",
    },
    context: {
      consulted: "Searching your documents",
      andMore: (n) => `and ${n} more`,
    },
    composer: {
      placeholder: "Ask a question...",
      ragEmptyHint:
        "Document search is enabled with an empty index — add files in the Documents tab.",
      shortcutHint: "Enter to send, Shift+Enter for new line",
      sending: "Generating...",
      send: "Send",
      stop: "Stop generating",
      stopHint: "Esc to stop generating",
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
      installed: (size) => `Installed · ${size}`,
      deleteModel: "Delete",
      confirmDelete: (size) => `Delete and free ${size}`,
      cancelDelete: "Cancel",
      deleteHint: "Unload the model to be able to delete it.",
      more: "More",
      loaded: "Loaded",
      catalogNotes: {
        "llama3.2-1b-q4": "Ultra-lightweight for 4 GB RAM PCs with a browser open.",
        "qwen2.5-1.5b-q4": "Strong multilingual instruction following on 4 GB RAM PCs.",
        "qwen2.5-3b-q4": "Best quality-to-speed balance for 8 GB RAM laptops.",
        "gemma3-4b-q4":
          "Sharp writing and instruction following for 8 GB RAM or 4-6 GB GPUs.",
        "qwen2.5-7b-q4": "Sweet-spot general model for 16 GB RAM or 6-8 GB VRAM GPUs.",
        "qwen2.5-coder-7b-q4":
          "Specialized coding model for 16 GB RAM or 8 GB VRAM GPUs.",
        "qwen2.5-14b-q4": "High capability for 24-32 GB RAM or 12-16 GB VRAM GPUs.",
        "qwen2.5-32b-q4":
          "Frontier-class local reasoning for 32-48+ GB RAM or 24 GB VRAM.",
        "nomic-embed-text-v1.5-q8":
          "Lightweight embeddings (~150 MB) for hybrid semantic search in local RAG.",
      },
    },
    ragView: {
      title: "Your indexed documents",
      subtitle:
        "Indexed locally in SQLite FTS5 with BM25 ranking — no full-file cloud uploads and no PyTorch memory overhead.",
      ownHeading: "Documents you indexed",
      ownDesc:
        "Your own files and notes. The model reads them with the rag_search tool — DevDocs documentation is a separate corpus, with its own page and its own search.",
      ingestHeading: "Index file or folder",
      ingestDesc:
        "Supports Markdown, plain text, source code, and PDFs (when pypdf is installed).",
      ingestPlaceholder: "e.g. C:\\Users\\you\\Documents\\notes",
      ingestBtn: "Index path",
      ingesting: "Indexing...",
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
      docsetsElsewhere: (pages, sets) =>
        `${pages.toLocaleString("en-US")} more pages sit in ${
          sets === 1 ? "1 DevDocs set" : `${sets} DevDocs sets`
        }, outside this table and read by the search_docs tool.`,
      docsetsOpenBtn: "Open reference documentation",
    },
    docsView: {
      title: "Reference documentation",
      subtitle:
        "DevDocs sets downloaded into the local index. The model reads them with the search_docs tool — your own files live under “Your documents”, a separate corpus with a separate search.",
    },
    docsets: {
      heading: "DevDocs catalogue",
      desc: "Pick documentation sets to download. Once indexed they work offline, with no further trip to the internet.",
      onlineOnly: "Needs the internet",
      searchPlaceholder: "Search the catalogue (python, react, postgres...)",
      loadBtn: "Load catalogue",
      loading: "Loading catalogue...",
      offlineTitle: "Catalogue unavailable",
      offlineDesc: "Could not reach devdocs.io. Whatever is already indexed keeps working offline.",
      staleTitle: "Tico service out of date",
      staleDesc: "The running service does not know this feature. Quit and reopen Tico to load the new version.",
      retryBtn: "Try again",
      installBtn: "Index",
      installedTag: "Indexed",
      tooLargeTag: "Too large",
      removeBtn: "Remove",
      noResults: (q) => `No docset matches “${q}”.`,
      resultCount: (shown, total) => `${shown} of ${total} docsets`,
      installedHeading: (n) =>
        n === 0 ? "Indexed on this machine" : `Indexed on this machine (${n})`,
      installedEmpty: "No documentation set indexed yet.",
      pagesCount: (n) => (n === 1 ? "1 page" : `${n} pages`),
      downloading: (done, total) => `Downloading ${done} of ${total} MB`,
      indexing: (done, total) => `Indexing ${done} of ${total} pages`,
      jobDone: (slug) => `“${slug}” is indexed and ready to search offline.`,
      jobError: "Indexing failed",
      cancelBtn: "Cancel",
      busyNote: "An indexing job is already running.",
      sizeMb: (mb) => `${mb} MB`,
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
      enterKey: (engine) => `Enter the ${engine} key`,
      keyDialogTitle: (engine) => `${engine} key`,
      keyStoredNote: "Saved on this computer only, in ~/.tico/config.json.",
      configured: "configured",
      notConfigured: "not configured",
      saveKeyBtn: "Save key",
      cancelBtn: "Cancel",
      keysSavedFeedback: "Keys saved.",
    },
  },
};
