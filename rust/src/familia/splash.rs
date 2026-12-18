//! Tela de carregamento da Alpha IDE, no padrão da família (PneumaCAD, EletroSim): à esquerda,
//! um editor onde um programa em C vai sendo escrito sozinho, letra por letra; à direita, o logo,
//! o nome, a etapa atual e uma barra fina de progresso. Um clique ou Esc pula.
use super::logo;
use eframe::egui::{self, Align2, Color32, FontId, Rect, Stroke, StrokeKind, TextureHandle, pos2, text::LayoutJob, vec2};

/// Tamanho da janela enquanto a tela de carregamento aparece.
pub const SIZE: [f32; 2] = [640.0, 360.0];
/// Tempo mínimo na tela; o código termina de ser escrito pouco antes do fim.
pub const MIN_SECONDS: f32 = 2.2;

const fn hex(c: u32) -> Color32 {
    Color32::from_rgb((c >> 16) as u8, (c >> 8) as u8, c as u8)
}
const C_BACK: Color32 = hex(0x111111);
const C_EDITOR: Color32 = hex(0x161616);
const C_TABS: Color32 = hex(0x0e0e0e);
const C_GUTTER: Color32 = hex(0x4a4a4a);
const C_TEXT: Color32 = hex(0xeeeeee);
const C_MUTED: Color32 = hex(0x8c8c8c);
const C_TRACK: Color32 = hex(0x2a2a2a);
const C_RED: Color32 = hex(0xc62828);
const C_CODE: Color32 = hex(0xcccccc);
const C_KW: Color32 = hex(0xc586c0);
const C_TYPE: Color32 = hex(0x4ec9b0);
const C_FN: Color32 = hex(0xdcdcaa);
const C_STR: Color32 = hex(0xce9178);
const C_NUM: Color32 = hex(0xb5cea8);
const C_CMT: Color32 = hex(0x6a9955);
const C_PRE: Color32 = hex(0x9cdcfe);

/// O programa que aparece sendo escrito.
pub const CODE: &str = "#include \"pico/stdlib.h\"

#define LED 25

int main(void) {
    stdio_init_all();
    gpio_init(LED);
    gpio_set_dir(LED, GPIO_OUT);

    while (true) {
        gpio_put(LED, 1);   // liga
        sleep_ms(250);
        gpio_put(LED, 0);   // desliga
        sleep_ms(250);
    }
}";

/// Etapas mostradas conforme o progresso avança (a última pode virar "Abrindo <arquivo>").
pub const STEPS: [&str; 5] = ["Iniciando", "Lendo as placas", "Lendo preferências", "Preparando o editor", "Abrindo o projeto"];

pub fn step_name(progress: f32) -> &'static str {
    STEPS[((progress * STEPS.len() as f32) as usize).min(STEPS.len() - 1)]
}

/// Textura do logo, para desenhar sobre a tela escura.
pub fn logo_texture(ctx: &egui::Context) -> TextureHandle {
    let side = 192;
    let image = egui::ColorImage::from_rgba_unmultiplied([side, side], &logo::rgba(side as u32));
    ctx.load_texture("logo-alpha-ide", image, egui::TextureOptions::LINEAR)
}

/// Quantos caracteres do código aparecem com este progresso (termina em 85% do tempo).
pub fn typed_chars(progress: f32) -> usize {
    let total = CODE.chars().count();
    ((progress / 0.85).clamp(0.0, 1.0) * total as f32).round() as usize
}

/// Cor de cada caractere de uma linha de C (realce simples, só para a tela de carregamento).
pub fn colors(line: &str) -> Vec<Color32> {
    let chars: Vec<char> = line.chars().collect();
    let mut out = vec![C_CODE; chars.len()];
    if line.trim_start().starts_with("# ") {
        // comentário de Python
        return vec![C_CMT; chars.len()];
    }
    if line.trim_start().starts_with('#') {
        let start = line.len() - line.trim_start().len();
        let word_end = chars.iter().skip(start).position(|c| c.is_whitespace()).map_or(chars.len(), |p| p + start);
        out[start..word_end].fill(C_PRE);
    }
    let mut i = 0;
    while i < chars.len() {
        let c = chars[i];
        if c == '/' && chars.get(i + 1) == Some(&'/') {
            out[i..].fill(C_CMT);
            break;
        }
        if c == '"' {
            let end = chars.iter().skip(i + 1).position(|&c| c == '"').map_or(chars.len(), |p| p + i + 2).min(chars.len());
            out[i..end].fill(C_STR);
            i = end;
            continue;
        }
        if c.is_ascii_digit() && (i == 0 || !chars[i - 1].is_alphanumeric() && chars[i - 1] != '_') {
            let end = chars.iter().skip(i).position(|c| !c.is_ascii_alphanumeric()).map_or(chars.len(), |p| p + i);
            out[i..end].fill(C_NUM);
            i = end;
            continue;
        }
        if c.is_alphabetic() || c == '_' {
            let end = chars.iter().skip(i).position(|c| !(c.is_alphanumeric() || *c == '_')).map_or(chars.len(), |p| p + i);
            let word: String = chars[i..end].iter().collect();
            let color = match word.as_str() {
                "while" | "return" | "if" | "else" | "for" | "true" | "false" | "from" | "import" | "def" | "class" | "in" | "elif" | "pass"
                | "True" | "False" | "None" => Some(C_KW),
                "int" | "void" => Some(C_TYPE),
                "LED" | "GPIO_OUT" => Some(C_PRE),
                _ if chars.get(end) == Some(&'(') => Some(C_FN),
                _ => None,
            };
            if let Some(color) = color {
                if out[i] == C_CODE {
                    out[i..end].fill(color);
                }
            }
            i = end;
            continue;
        }
        i += 1;
    }
    out
}

/// Desenha a tela inteira em `rect` (pensada para 640 × 360). `time` faz o cursor piscar.
pub fn paint(p: &egui::Painter, rect: Rect, progress: f32, step: &str, logo: &TextureHandle, time: f64) {
    let progress = progress.clamp(0.0, 1.0);
    p.rect_filled(rect, 0.0, C_BACK);
    let left = Rect::from_min_size(rect.min, vec2(rect.width() * 0.56, rect.height()));
    p.rect_filled(left, 0.0, C_EDITOR);

    // Barra de abas com "main.c" ativa
    let tabs = Rect::from_min_size(left.min, vec2(left.width(), 30.0));
    p.rect_filled(tabs, 0.0, C_TABS);
    let tab = Rect::from_min_size(tabs.min, vec2(92.0, 30.0));
    p.rect_filled(tab, 0.0, C_EDITOR);
    p.rect_filled(Rect::from_min_size(tab.min, vec2(tab.width(), 2.0)), 0.0, C_RED);
    p.text(pos2(tab.min.x + 14.0, tab.center().y + 1.0), Align2::LEFT_CENTER, "main.c", FontId::proportional(12.0), C_TEXT);

    // Código sendo escrito, com números de linha e cursor
    let font = FontId::monospace(12.5);
    let line_h = 18.0;
    let x_num = left.min.x + 30.0;
    let x_code = left.min.x + 44.0;
    let mut y = tabs.max.y + 12.0;
    let mut left_to_type = typed_chars(progress);
    let mut cursor = None;
    for (n, line) in CODE.lines().enumerate() {
        if left_to_type == 0 && cursor.is_some() {
            break;
        }
        let count = line.chars().count();
        let shown = left_to_type.min(count);
        p.text(pos2(x_num, y), Align2::RIGHT_TOP, (n + 1).to_string(), font.clone(), C_GUTTER);
        let mut job = LayoutJob::default();
        for (c, color) in line.chars().zip(colors(line)).take(shown) {
            job.append(&c.to_string(), 0.0, egui::TextFormat::simple(font.clone(), color));
        }
        let galley = p.layout_job(job);
        let end_x = x_code + galley.size().x;
        p.galley(pos2(x_code, y), galley, C_CODE);
        if shown < count || left_to_type <= count {
            cursor = Some(pos2(end_x, y));
            left_to_type = 0;
        } else {
            left_to_type -= count + 1; // a quebra de linha conta como um caractere
        }
        y += line_h;
    }
    if let Some(c) = cursor {
        if (time * 2.0).fract() < 0.6 || progress < 0.85 {
            p.rect_filled(Rect::from_min_size(c + vec2(1.0, 1.0), vec2(2.0, 15.0)), 0.0, C_RED);
        }
    }

    // Lado direito: logo, nome, etapa e barra
    let tx = left.max.x + 30.0;
    let side = 64.0;
    p.image(logo.id(), Rect::from_min_size(pos2(tx - 2.0, rect.min.y + 36.0), vec2(side, side)), Rect::from_min_max(pos2(0.0, 0.0), pos2(1.0, 1.0)), Color32::WHITE);
    p.text(pos2(tx, rect.min.y + 114.0), Align2::LEFT_TOP, "Alpha IDE", FontId::proportional(30.0), C_TEXT);
    p.text(pos2(tx + 1.0, rect.min.y + 154.0), Align2::LEFT_TOP, "Programação de microcontroladores", FontId::proportional(12.5), C_MUTED);
    p.text(pos2(tx + 1.0, rect.min.y + 174.0), Align2::LEFT_TOP, "ESP32 · Pico · Arduino · PIC18", FontId::proportional(11.5), C_MUTED);
    let bar_w = rect.max.x - tx - 30.0;
    let step = elide(p, step, bar_w, 12.0);
    p.text(pos2(tx + 1.0, rect.max.y - 66.0), Align2::LEFT_TOP, step, FontId::proportional(12.0), C_TEXT);
    let bar = Rect::from_min_size(pos2(tx, rect.max.y - 42.0), vec2(bar_w, 3.0));
    p.rect_filled(bar, 1.5, C_TRACK);
    if progress > 0.0 {
        p.rect_filled(Rect::from_min_size(bar.min, vec2(bar.width() * progress, bar.height())), 1.5, C_RED);
    }
    let version = format!("versão {}", env!("CARGO_PKG_VERSION"));
    p.text(pos2(rect.max.x - 30.0, rect.max.y - 22.0), Align2::RIGHT_CENTER, version, FontId::proportional(10.5), C_MUTED);
    p.rect_stroke(rect.shrink(0.5), 0.0, Stroke::new(1.0, hex(0x333333)), StrokeKind::Inside);
}

/// Corta o texto com reticências para caber em `width` (nomes de arquivo longos).
fn elide(p: &egui::Painter, text: &str, width: f32, size: f32) -> String {
    let fits = |t: &str| p.layout_no_wrap(t.to_owned(), FontId::proportional(size), C_TEXT).size().x <= width;
    if fits(text) {
        return text.to_owned();
    }
    let mut chars: Vec<char> = text.chars().collect();
    while chars.len() > 1 {
        chars.pop();
        let t: String = chars.iter().collect::<String>() + "…";
        if fits(&t) {
            return t;
        }
    }
    "…".to_owned()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn codigo_escrito_ate_o_fim() {
        assert_eq!(typed_chars(0.0), 0);
        assert_eq!(typed_chars(1.0), CODE.chars().count());
        assert!(typed_chars(0.4) < typed_chars(0.6));
    }

    #[test]
    fn realce_basico() {
        let c = colors("    gpio_put(LED, 1);   // liga");
        assert_eq!(c[4], C_FN);
        assert_eq!(c[13], C_PRE);
        assert_eq!(c[18], C_NUM);
        assert_eq!(*c.last().unwrap(), C_CMT);
        let inc = colors("#include \"pico/stdlib.h\"");
        assert_eq!(inc[0], C_PRE);
        assert_eq!(inc[10], C_STR);
    }
}
