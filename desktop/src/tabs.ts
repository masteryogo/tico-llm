/**
 * The screens the main area can show.
 *
 * Declared here, alone, because it was declared twice before - identical
 * copies in `App.tsx` and `Sidebar.tsx`, comment included. Two declarations of
 * one type do not disagree loudly: adding a screen to one of them leaves the
 * other accepting a value it never names, and the mismatch surfaces at some
 * call site instead of at the definition. One home, one edit.
 *
 * "providers" left when settings became a dialog: a dialog is not a
 * destination, so it cannot be a value of whatever screen is showing.
 *
 * "rag" is the user's own indexed documents, reached by `rag_search`; "docs"
 * is the DevDocs library, reached by `search_docs`. They are separate screens
 * because they are separate collections behind separate tools - sharing one
 * screen implied an index that does not exist.
 */
export type Tab = "chat" | "models" | "rag" | "docs";
