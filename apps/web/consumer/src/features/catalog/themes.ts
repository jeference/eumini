import type { Schemas } from "@eumini/api-client";
import { THEME_LABEL } from "@eumini/ui/lib/themes";
import { env } from "@eumini/web-core/env";

export { themeLabel } from "@eumini/ui/lib/themes";

export type Theme = Schemas["ThemeEnum"];

type ThemeInfo = {
  id: Theme;
  label: string;
  /** Miniatura de exemplo, no bucket público da plataforma. */
  image: string;
};

const theme = (id: Theme): ThemeInfo => ({
  id,
  label: THEME_LABEL[id] ?? id,
  image: `${env.assetsUrl}/themes/${id}-v1.webp`,
});

/** Temas do envio da foto, na ordem dos cards. O tema muda acessórios e roupa, não o preço. */
export const THEMES: ThemeInfo[] = [theme("christmas"), theme("gta6")];
