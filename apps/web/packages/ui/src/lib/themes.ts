/** Rótulos dos temas do envio da foto. O consumer tem o catálogo completo, com imagens. */
export const THEME_LABEL: Record<string, string> = {
  christmas: "Natal",
  gta6: "GTA VI",
};

/** Rótulo do tema, que vem da API como texto ("" é sem tema). */
export function themeLabel(id: string): string {
  return THEME_LABEL[id] ?? id;
}
