//! Logo da Alpha IDE no padrão da família: o "A" branco em dobradura de papel, num quadrado
//! vermelho de cantos arredondados, com "IDE" embaixo (como o P com "CAD" do PneumaCAD e o E com
//! "SIM" do EletroSim). A letra tem duas pernas retas, o topo com os dois cantos chanfrados a 45°,
//! uma faixa diagonal que separa a perna da esquerda da barra do meio e duas dobras mais claras.
//!
//! Desenhado por geometria numa caixa de 100 × 100 e rasterizado sem dependências, para o ícone
//! da janela, a tela de carregamento, a tela de início e os arquivos .ico.

/// Vermelho do quadrado (o vermelho da Alpha IDE, mais vivo para ícone) e vermelho-escuro da aba do arquivo.
pub const RED: [u8; 3] = [0xc6, 0x28, 0x28];
pub const DARK: [u8; 3] = [0x6b, 0x14, 0x14];
/// Branco da letra e vermelho-claro das dobras sobre o branco.
pub const WHITE: [u8; 3] = [0xff, 0xff, 0xff];
pub const LIGHT_FOLD: [u8; 3] = [0xf3, 0xb4, 0xb4];

/// Dobras: logo abaixo do chanfro de cima (na perna esquerda) e onde a faixa entra no olho.
const FOLD_TOP: [(f32, f32); 3] = [(20.0, 30.0), (40.0, 30.0), (40.0, 37.0)];
const FOLD_CUT: [(f32, f32); 3] = [(40.0, 48.0), (47.0, 48.0), (40.0, 62.0)];

fn in_triangle(p: (f32, f32), t: &[(f32, f32); 3]) -> bool {
    let s = |a: (f32, f32), b: (f32, f32), c: (f32, f32)| (a.0 - c.0) * (b.1 - c.1) - (b.0 - c.0) * (a.1 - c.1);
    let (d1, d2, d3) = (s(p, t[0], t[1]), s(p, t[1], t[2]), s(p, t[2], t[0]));
    !((d1 < 0.0 || d2 < 0.0 || d3 < 0.0) && (d1 > 0.0 || d2 > 0.0 || d3 > 0.0))
}

/// Contorno do A na caixa de 100 (a letra ocupa x 20..80, y 10..90).
fn letter(x: f32, y: f32) -> bool {
    let chamfer = (x - 20.0) + (y - 10.0) >= 20.0 && (80.0 - x) + (y - 10.0) >= 20.0;
    let top = (10.0..=30.0).contains(&y) && (20.0..=80.0).contains(&x);
    let left = (20.0..=40.0).contains(&x) && (10.0..=90.0).contains(&y);
    let right = (60.0..=80.0).contains(&x) && (10.0..=90.0).contains(&y);
    let cross = (50.0..=66.0).contains(&y) && (40.0..=60.0).contains(&x);
    // faixa a 45° que sai da borda esquerda e sobe até o olho, acima da barra do meio
    let cut = x <= 40.0 && (74.0..=88.0).contains(&(x + y));
    chamfer && (top || left || right || cross) && !cut
}

/// Cor do A no ponto (x, y) da caixa de 100: branco, dobras vermelho-claras, ou nada fora da letra.
pub fn sample(x: f32, y: f32) -> Option<[u8; 3]> {
    if !letter(x, y) {
        return None;
    }
    if in_triangle((x, y), &FOLD_TOP) || in_triangle((x, y), &FOLD_CUT) { Some(LIGHT_FOLD) } else { Some(WHITE) }
}

/// Letra com `k` de escala em torno de (cx, cy).
fn letter_at(x: f32, y: f32, k: f32, cx: f32, cy: f32) -> Option<[u8; 3]> {
    sample((x - cx) / k + 50.0, (y - cy) / k + 50.0)
}

/// Quadrado de cantos arredondados que ocupa a caixa de 100 × 100 (mesmo raio do PneumaCAD e do EletroSim).
fn rounded_square(x: f32, y: f32) -> bool {
    let r = 22.0;
    let (cx, cy) = (x.clamp(r, 100.0 - r), y.clamp(r, 100.0 - r));
    (0.0..=100.0).contains(&x) && (0.0..=100.0).contains(&y) && (x - cx).powi(2) + (y - cy).powi(2) <= r * r
}

/// Letras "IDE" em traço reto, com cantos chanfrados como os de "CAD" e "SIM".
fn ide(x: f32, y: f32) -> bool {
    let (y0, h, w, t, gap, c) = (68.5, 14.0, 12.0, 3.4, 4.0, 3.6);
    let y1 = y0 + h;
    if !(y0..=y1).contains(&y) {
        return false;
    }
    let x0 = 50.0 - (3.0 * w + 2.0 * gap) / 2.0;
    let i = ((x - x0) / (w + gap)).floor();
    if !(0.0..3.0).contains(&i) {
        return false;
    }
    let l = x0 + i * (w + gap);
    let r = l + w;
    if x > r {
        return false;
    }
    let mid = (l + r) / 2.0;
    match i as u8 {
        // I: haste no meio com barras em cima e embaixo
        0 => (x - mid).abs() <= t / 2.0 || y <= y0 + t || y >= y1 - t,
        // D: contorno com os dois cantos da direita chanfrados
        1 => {
            let open = x > l + t && x < r - t && y > y0 + t && y < y1 - t;
            !open && (r - x) + (y - y0) >= c && (r - x) + (y1 - y) >= c
        }
        // E: haste e três barras (a do meio mais curta); canto de cima à esquerda chanfrado
        _ => {
            let m = y0 + h / 2.0;
            let bar = y <= y0 + t || y >= y1 - t || ((m - t / 2.0..=m + t / 2.0).contains(&y) && x <= r - 2.0);
            (x <= l + t || bar) && (x - l) + (y - y0) >= c
        }
    }
}

/// Logo do app: quadrado vermelho com o A branco e "IDE" embaixo.
pub fn badge(x: f32, y: f32) -> Option<[u8; 3]> {
    if !rounded_square(x, y) {
        return None;
    }
    if ide(x, y) {
        return Some(WHITE);
    }
    Some(letter_at(x, y, 0.56, 50.0, 37.0).unwrap_or(RED))
}

/// Logo nos tamanhos pequenos (até 24 px), onde "IDE" não daria para ler: só o A, maior.
pub fn badge_small(x: f32, y: f32) -> Option<[u8; 3]> {
    if !rounded_square(x, y) {
        return None;
    }
    Some(letter_at(x, y, 0.74, 50.0, 50.0).unwrap_or(RED))
}

/// Desenho do lado direito do ícone do .alf (o Felipe vai escolher um dos dois).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum IconeArquivo {
    /// Microcontrolador pequeno, três pinos de cada lado.
    Chip,
    /// Algumas linhas de código, com recuo.
    Codigo,
}

/// Desenho usado hoje no .alf (no .exe, no instalador e na galeria).
pub const ICONE_ARQUIVO: IconeArquivo = IconeArquivo::Chip;

/// Folha deitada no vermelho do logo, com o canto de cima dobrado em vermelho-escuro e o A à esquerda.
fn sheet(x: f32, y: f32) -> Option<Option<[u8; 3]>> {
    let (x0, y0, x1, y1, fold) = (1.5, 17.0, 98.5, 83.0, 22.0);
    if !(x0..=x1).contains(&x) || !(y0..=y1).contains(&y) {
        return Some(None);
    }
    if x > x1 - fold && y < y0 + fold {
        if (x - (x1 - fold)) + (y0 - y) > 0.0 {
            return Some(None);
        }
        return Some(Some(DARK));
    }
    letter_at(x, y, 0.5, 27.0, 51.0).map(|c| Some(c))
}

/// Microcontrolador pequeno: corpo com contorno, marca do pino 1 e três pinos de cada lado.
fn small_chip(x: f32, y: f32) -> bool {
    let (cx0, cy0, cx1, cy1, s) = (63.0, 42.0, 79.0, 66.0, 2.2);
    if (cx0..=cx1).contains(&x) && (cy0..=cy1).contains(&y) {
        let ring = x <= cx0 + s || x >= cx1 - s || y <= cy0 + s || y >= cy1 - s;
        let dot = (x - (cx0 + 4.6)).powi(2) + (y - (cy0 + 4.6)).powi(2) <= 1.8f32.powi(2);
        return ring || dot;
    }
    (0..3).any(|k| {
        let py = cy0 + 5.0 + k as f32 * 7.0;
        (py - 1.2..=py + 1.2).contains(&y) && ((cx0 - 4.5..cx0).contains(&x) || (cx1 + 0.01..=cx1 + 4.5).contains(&x))
    })
}

/// Linhas de código: barras arredondadas de comprimentos diferentes, a do meio recuada.
fn code_lines(x: f32, y: f32) -> Option<[u8; 3]> {
    // (início, fim, y): a primeira é um comentário, mais clara
    const LINES: [(f32, f32, f32); 5] = [(56.0, 80.0, 44.0), (56.0, 74.0, 51.0), (62.0, 88.0, 58.0), (62.0, 80.0, 65.0), (56.0, 68.0, 72.0)];
    let h = 2.4;
    for (i, &(a, b, cy)) in LINES.iter().enumerate() {
        if (cy - h..=cy + h).contains(&y) {
            let dx = if x < a + h { a + h - x } else if x > b - h { x - (b - h) } else { 0.0 };
            if dx * dx + (y - cy).powi(2) <= h * h {
                return Some(if i == 0 { LIGHT_FOLD } else { WHITE });
            }
        }
    }
    None
}

/// Ícone dos arquivos .alf com o desenho escolhido à direita do A.
pub fn document_with(x: f32, y: f32, icone: IconeArquivo) -> Option<[u8; 3]> {
    if let Some(c) = sheet(x, y) {
        return c;
    }
    let on = match icone {
        IconeArquivo::Chip => small_chip(x, y).then_some(WHITE),
        IconeArquivo::Codigo => code_lines(x, y),
    };
    Some(on.unwrap_or(RED))
}

/// Ícone dos arquivos .alf (desenho de [`ICONE_ARQUIVO`]).
pub fn document(x: f32, y: f32) -> Option<[u8; 3]> {
    document_with(x, y, ICONE_ARQUIVO)
}

/// Rasteriza `f` (caixa de 100 × 100) em RGBA de `size` × `size`, com antisserrilhado 4 × 4.
pub fn render(size: u32, f: impl Fn(f32, f32) -> Option<[u8; 3]>) -> Vec<u8> {
    let n = 4;
    let s = size as f32;
    let mut out = Vec::with_capacity((size * size * 4) as usize);
    for j in 0..size {
        for i in 0..size {
            let (mut r, mut g, mut b, mut a) = (0f32, 0f32, 0f32, 0f32);
            for sj in 0..n {
                for si in 0..n {
                    let x = (i as f32 + (si as f32 + 0.5) / n as f32) / s * 100.0;
                    let y = (j as f32 + (sj as f32 + 0.5) / n as f32) / s * 100.0;
                    if let Some(c) = f(x, y) {
                        r += c[0] as f32;
                        g += c[1] as f32;
                        b += c[2] as f32;
                        a += 1.0;
                    }
                }
            }
            if a > 0.0 {
                out.extend([(r / a) as u8, (g / a) as u8, (b / a) as u8, (a / (n * n) as f32 * 255.0).round() as u8]);
            } else {
                out.extend([0, 0, 0, 0]);
            }
        }
    }
    out
}

/// Logo em RGBA (sem "IDE" abaixo de 32 px).
pub fn rgba(size: u32) -> Vec<u8> {
    if size < 32 { render(size, badge_small) } else { render(size, badge) }
}

/// Ícone dos arquivos .alf em RGBA.
pub fn document_rgba(size: u32) -> Vec<u8> {
    render(size, document)
}

/// Ícone dos arquivos .alf em RGBA, com um desenho à escolha.
pub fn document_rgba_with(size: u32, icone: IconeArquivo) -> Vec<u8> {
    render(size, |x, y| document_with(x, y, icone))
}

/// Ícone da janela (barra de tarefas e Alt+Tab).
pub fn window_icon() -> eframe::egui::IconData {
    eframe::egui::IconData { rgba: rgba(128), width: 128, height: 128 }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn letra_tem_chanfros_corte_e_dobras() {
        assert_eq!(sample(30.0, 80.0), Some(WHITE)); // perna esquerda
        assert_eq!(sample(70.0, 80.0), Some(WHITE)); // perna direita
        assert_eq!(sample(50.0, 40.0), None); // olho
        assert_eq!(sample(50.0, 80.0), None); // abertura de baixo
        assert_eq!(sample(50.0, 58.0), Some(WHITE)); // barra do meio
        assert_eq!(sample(30.0, 51.0), None); // faixa diagonal
        assert_eq!(sample(21.0, 11.0), None); // chanfro da esquerda
        assert_eq!(sample(79.0, 11.0), None); // chanfro da direita
        assert_eq!(sample(38.0, 31.0), Some(LIGHT_FOLD)); // dobra de cima
        let img = rgba(32);
        assert_eq!(img.len(), 32 * 32 * 4);
        assert_eq!(img[3], 0); // canto arredondado fica transparente
        assert_eq!(badge(50.0, 1.0), Some(RED));
        assert_eq!(badge(2.0, 2.0), None);
        assert_eq!(document(97.0, 18.0), None); // canto dobrado
        assert_eq!(document(5.0, 80.0), Some(RED)); // folha
    }
}
