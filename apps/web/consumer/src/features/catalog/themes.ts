import type { Schemas } from "@eumini/api-client";
import { THEME_LABEL } from "@eumini/ui/lib/themes";
import { env } from "@eumini/web-core/env";

import type { Category } from "@/features/catalog/categories";

export { themeLabel } from "@eumini/ui/lib/themes";

export type Theme = Schemas["ThemeEnum"];

/** Temas do envio da foto, na ordem dos cards. O tema muda acessórios e roupa, não o preço. */
export const THEMES: Theme[] = ["christmas", "gta6"];

/** Card de um tema na página de uma categoria: a miniatura mostra o tema naquela categoria. */
export function themeCard(theme: Theme, category: Category) {
  return {
    id: theme,
    label: THEME_LABEL[theme] ?? theme,
    image: `${env.assetsUrl}/themes/${theme}-${category}-v1.webp`,
  };
}
