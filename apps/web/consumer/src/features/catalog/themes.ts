import type { Schemas } from "@eumini/api-client";
import { THEME_LABEL } from "@eumini/ui/lib/themes";
import { env } from "@eumini/web-core/env";

import type { Category } from "@/features/catalog/categories";

export { themeLabel } from "@eumini/ui/lib/themes";

export type Theme = Schemas["ThemeEnum"];

/** Temas do envio da foto, na ordem dos cards. O tema muda acessórios e roupa, não o preço. */
export const THEMES: Theme[] = ["christmas", "gta6"];

// Versão das miniaturas de cada tema no bucket, que guarda cache para sempre: imagem nova pede
// versão nova (`VERSOES` em docs/assets-plataforma/gerar_temas.py). GTA VI v2: com a logo na base.
const IMAGE_VERSION: Record<Theme, number> = { christmas: 1, gta6: 2 };

/** Card de um tema na página de uma categoria: a miniatura mostra o tema naquela categoria. */
export function themeCard(theme: Theme, category: Category) {
  return {
    id: theme,
    label: THEME_LABEL[theme] ?? theme,
    image: `${env.assetsUrl}/themes/${theme}-${category}-v${IMAGE_VERSION[theme]}.webp`,
  };
}
