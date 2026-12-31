//! Interface com o mesmo visual da versão PyQt6 (ui/*.py da branch principal):
//! barra de menus, barra de ícones, abas, galeria "Seus projetos" (tela de início da família),
//! painel inferior, painel do assistente e barra de status.
use super::*;
use crate::look::{self, BORDER_MID, Icon, hex};
use eframe::egui::{Layout, Rect, Sense, Stroke, UiBuilder, Vec2, pos2, vec2};
use std::time::SystemTime;

/// Um projeto da galeria "Seus projetos".
#[derive(Clone)]
pub(super) struct SketchItem {
    path: PathBuf,
    name: String,
    /// Nome curto da placa (ESP32, Pico, PIC18…), vazio quando o projeto não diz.
    board: String,
    lang: String,
    modified: SystemTime,
    main: Option<PathBuf>,
    /// Primeiras linhas do arquivo principal, para a miniatura do card.
    preview: Vec<String>,
}

const TEXT_BB: Color32 = hex(0xbbbbbb);
const TEXT_DD: Color32 = hex(0xdddddd);
const TEXT_99: Color32 = hex(0x999999);
const TEXT_66: Color32 = hex(0x666666);

/// Grupos do submenu Debug ▸ Templates, com os mesmos nomes do menubar.py.
const TEMPLATE_MENU: &[(&str, &[(&str, &str)])] = &[
    (
        "⚡ ESP32",
        &[
            ("Blink LED (C/ESP-IDF)", "esp32_blink"),
            ("GPIO: botão + LED (C/ESP-IDF)", "esp32_gpio_read"),
            ("Blink MicroPython", "esp32_micropython"),
            ("WiFi scan (MicroPython)", "esp32_wifi"),
        ],
    ),
    (
        "🔵 Arduino R4 WiFi",
        &[
            ("Blink LED", "r4_blink"),
            ("Matriz LED 12×8", "r4_led_matrix"),
            ("Conectar WiFi", "r4_wifi_connect"),
            ("RTC — Relógio", "r4_rtc"),
            ("DAC — Onda senoidal", "r4_dac"),
        ],
    ),
    (
        "🔴 PIC18F4550",
        &[
            ("Blink LED (XC8)", "pic18_blink"),
            ("Botão + LED (XC8)", "pic18_gpio"),
            ("USB CDC — Serial virtual", "pic18_usb_cdc"),
            ("Interrupções remapeadas", "pic18_interrupts"),
        ],
    ),
];

fn scan_sketchbook() -> Vec<SketchItem> {
    let root = paths::projects_root();
    let mut dirs: Vec<(SystemTime, PathBuf)> = std::fs::read_dir(&root)
        .map(|rd| {
            rd.flatten()
                .map(|e| e.path())
                .filter(|p| p.is_dir() || alpha_ide::core::pacote::is_package(p))
                .filter(|p| {
                    let n = p.file_name().unwrap_or_default().to_string_lossy();
                    !n.starts_with('.') && n != "build" && n != "__pycache__"
                })
                .map(|p| {
                    (
                        std::fs::metadata(&p)
                            .and_then(|m| m.modified())
                            .unwrap_or(SystemTime::UNIX_EPOCH),
                        p,
                    )
                })
                .collect()
        })
        .unwrap_or_default();
    dirs.sort_by(|a, b| b.0.cmp(&a.0));
    dirs.truncate(50);
    dirs.into_iter()
        .map(|(t, p)| {
            let name = project::display_name(&p);
            let (mut board, mut lang) = (String::new(), String::new());
            // Arquivo .alf: lê de dentro dele, sem abrir; pasta de projeto antigo: lê da pasta.
            let packed = project::peek(&p);
            if let Some(m) = packed.as_ref().map(|(m, _)| m.clone()).or_else(|| project::read_meta(&p)) {
                board = board_short(&m.placa);
                lang = match m.linguagem.to_lowercase().as_str() {
                    "python" => "MicroPython",
                    "c" if m.placa == "pic18f4550" => "C / XC8",
                    "c" => "C",
                    "ino" => "Arduino",
                    "verilog" | "v" => "Verilog",
                    _ => "",
                }
                .to_string();
            }
            let (main, preview) = match &packed {
                Some((_, text)) => (Some(p.clone()), preview_lines(text)),
                None => {
                    let main = project::main_file(&p);
                    let preview = main.as_deref().map(read_preview).unwrap_or_default();
                    (main, preview)
                }
            };
            SketchItem {
                main,
                path: p,
                name,
                board,
                lang,
                modified: t,
                preview,
            }
        })
        .collect()
}

/// Nome curto da placa para o selo do card.
fn board_short(id: &str) -> String {
    match id {
        "" => String::new(),
        "auto" => "Auto".into(),
        "rpi_pico" => "Pico".into(),
        "rpi_pico2" => "Pico 2".into(),
        "pic18f4550" => "PIC18".into(),
        "arduino_r4_wifi" => "UNO R4".into(),
        "tang_nano_9k" => "Tang Nano".into(),
        "cardputer" => "Cardputer".into(),
        _ => boards::BOARDS
            .iter()
            .find(|b| b.id == id)
            .map_or(id.to_string(), |b| b.name.to_string()),
    }
}

/// Até 8 linhas do começo do arquivo (só os primeiros 2 KB são lidos).
fn read_preview(path: &Path) -> Vec<String> {
    use std::io::Read;
    let mut buf = vec![0u8; 2048];
    let n = std::fs::File::open(path)
        .and_then(|mut f| f.read(&mut buf))
        .unwrap_or(0);
    preview_lines(&String::from_utf8_lossy(&buf[..n]))
}

fn preview_lines(text: &str) -> Vec<String> {
    text.lines().take(8).map(|l| l.replace('\t', "    ")).collect()
}

/// "hoje, 14:20", "ontem, 09:10", "12 dez, 10:00" ou "12 dez 2025".
fn when_text(t: SystemTime) -> String {
    use chrono::Datelike;
    let t: chrono::DateTime<chrono::Local> = t.into();
    let today = chrono::Local::now().date_naive();
    let day = t.date_naive();
    const MONTHS: [&str; 12] = [
        "jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez",
    ];
    if day == today {
        format!("hoje, {}", t.format("%H:%M"))
    } else if today.pred_opt() == Some(day) {
        format!("ontem, {}", t.format("%H:%M"))
    } else if day.year() == today.year() {
        format!(
            "{} {}, {}",
            day.day(),
            MONTHS[day.month0() as usize],
            t.format("%H:%M")
        )
    } else {
        format!(
            "{} {} {}",
            day.day(),
            MONTHS[day.month0() as usize],
            day.year()
        )
    }
}

/// Contorno de retângulo com cantos arredondados (para a borda tracejada do "Novo projeto").
fn rounded_outline(rect: Rect, r: f32) -> Vec<egui::Pos2> {
    let mut pts = vec![];
    for (c, a0) in [
        (rect.right_top() + vec2(-r, r), -90.0f32),
        (rect.right_bottom() + vec2(-r, -r), 0.0),
        (rect.left_bottom() + vec2(r, -r), 90.0),
        (rect.left_top() + vec2(r, r), 180.0),
    ] {
        for i in 0..=6 {
            let a = (a0 + 15.0 * i as f32).to_radians();
            pts.push(c + vec2(a.cos(), a.sin()) * r);
        }
    }
    pts.push(pts[0]);
    pts
}

const RED: Color32 = hex(0xc62828);
const CARD: Color32 = hex(0x1b1b1b);
const CARD_TOP: Color32 = hex(0x131313);
const CARD_LINE: Color32 = hex(0x2c2c2c);

/// Primeiro card da galeria: borda tracejada vermelha com "+" e "Novo projeto".
fn new_card(p: &egui::Painter, rect: Rect, hovered: bool) {
    if hovered {
        p.rect_filled(rect, 12.0, RED.gamma_multiply(0.08));
    }
    let ink = if hovered { hex(0xe05555) } else { RED };
    p.extend(egui::Shape::dashed_line(
        &rounded_outline(rect.shrink(1.0), 11.0),
        Stroke::new(2.0, ink),
        7.0,
        5.0,
    ));
    let c = rect.center() - vec2(0.0, 14.0);
    p.line_segment(
        [c - vec2(0.0, 13.0), c + vec2(0.0, 13.0)],
        Stroke::new(2.2, ink),
    );
    p.line_segment(
        [c - vec2(13.0, 0.0), c + vec2(13.0, 0.0)],
        Stroke::new(2.2, ink),
    );
    p.text(
        rect.center() + vec2(0.0, 22.0),
        egui::Align2::CENTER_CENTER,
        "Novo projeto",
        FontId::proportional(15.0),
        ink,
    );
}

/// Card de um projeto: começo do código, selo da placa, ícone do .alf, nome, data, placa e linguagem.
fn project_card(
    ui: &egui::Ui,
    rect: Rect,
    hovered: bool,
    it: &SketchItem,
    alf: &egui::TextureHandle,
) {
    use egui::CornerRadius;
    let p = ui.painter();
    p.rect_filled(rect, 12.0, CARD);
    let top = Rect::from_min_max(rect.min, pos2(rect.max.x, rect.min.y + 132.0));
    p.rect_filled(
        top,
        CornerRadius {
            nw: 12,
            ne: 12,
            sw: 0,
            se: 0,
        },
        CARD_TOP,
    );
    let clip = p.with_clip_rect(Rect::from_min_max(
        top.min + vec2(1.0, 1.0),
        pos2(top.max.x - 10.0, top.max.y - 1.0),
    ));
    let font = FontId::monospace(10.5);
    if it.preview.is_empty() {
        clip.text(
            top.center(),
            egui::Align2::CENTER_CENTER,
            if it.main.is_some() {
                "Arquivo vazio"
            } else {
                "Sem código ainda"
            },
            FontId::proportional(12.0),
            TEXT_66,
        );
    }
    for (n, line) in it.preview.iter().enumerate() {
        let y = top.min.y + 12.0 + n as f32 * 14.5;
        clip.text(
            pos2(top.min.x + 22.0, y),
            egui::Align2::RIGHT_TOP,
            (n + 1).to_string(),
            font.clone(),
            hex(0x3c3c3c),
        );
        let mut job = LayoutJob::default();
        for (c, color) in line
            .chars()
            .zip(alpha_ide::familia::splash::colors(line))
            .take(60)
        {
            job.append(
                &c.to_string(),
                0.0,
                egui::TextFormat::simple(font.clone(), color.gamma_multiply(0.85)),
            );
        }
        clip.galley(pos2(top.min.x + 30.0, y), clip.layout_job(job), TEXT_BB);
    }
    // Selo da placa no canto do código
    if !it.board.is_empty() {
        let g = p.layout_no_wrap(it.board.clone(), FontId::proportional(10.5), hex(0xf0b4b4));
        let chip = Rect::from_min_size(
            pos2(top.max.x - g.size().x - 22.0, top.max.y - 26.0),
            vec2(g.size().x + 14.0, 18.0),
        );
        p.rect(
            chip,
            9.0,
            hex(0x2a1414),
            Stroke::new(1.0, hex(0x6b1f1f)),
            egui::StrokeKind::Inside,
        );
        p.galley(
            pos2(chip.min.x + 7.0, chip.center().y - g.size().y / 2.0),
            g,
            hex(0xf0b4b4),
        );
    }
    p.line_segment(
        [pos2(rect.min.x, top.max.y), pos2(rect.max.x, top.max.y)],
        Stroke::new(1.0, CARD_LINE),
    );
    p.rect_stroke(
        rect,
        12.0,
        Stroke::new(1.0, if hovered { RED } else { CARD_LINE }),
        egui::StrokeKind::Inside,
    );
    // Ícone do .alf, nome e informações
    p.image(
        alf.id(),
        Rect::from_min_size(pos2(rect.min.x + 12.0, top.max.y + 13.0), vec2(24.0, 24.0)),
        Rect::from_min_max(pos2(0.0, 0.0), pos2(1.0, 1.0)),
        Color32::WHITE,
    );
    let tw = rect.width() - 58.0;
    let nf = FontId::proportional(14.0);
    let name = look::elide(ui, &it.name, &nf, tw);
    let mut info = vec![when_text(it.modified)];
    if !it.board.is_empty() {
        info.push(it.board.clone());
    }
    if !it.lang.is_empty() {
        info.push(it.lang.clone());
    }
    let inf = FontId::proportional(11.5);
    let info = look::elide(ui, &info.join(" · "), &inf, rect.width() - 28.0);
    p.text(
        pos2(rect.min.x + 44.0, top.max.y + 25.0),
        egui::Align2::LEFT_CENTER,
        name,
        nf,
        hex(0xeeeeee),
    );
    p.text(
        pos2(rect.min.x + 14.0, top.max.y + 49.0),
        egui::Align2::LEFT_CENTER,
        info,
        inf,
        TEXT_99,
    );
}

fn copy_dir(from: &Path, to: &Path) -> std::io::Result<()> {
    std::fs::create_dir_all(to)?;
    for e in std::fs::read_dir(from)? {
        let e = e?;
        let dest = to.join(e.file_name());
        if e.file_type()?.is_dir() {
            copy_dir(&e.path(), &dest)?;
        } else {
            std::fs::copy(e.path(), dest)?;
        }
    }
    Ok(())
}

/// Abre o terminal do sistema na pasta (botão "Abrir PowerShell" da lateral).
fn open_system_terminal(dir: &Path) -> Result<(), String> {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NEW_CONSOLE: u32 = 0x10;
        let ps = std::process::Command::new("powershell.exe")
            .arg("-NoExit")
            .current_dir(dir)
            .creation_flags(CREATE_NEW_CONSOLE)
            .spawn();
        if ps.is_ok() {
            return Ok(());
        }
        return std::process::Command::new("cmd.exe")
            .arg("/K")
            .current_dir(dir)
            .creation_flags(CREATE_NEW_CONSOLE)
            .spawn()
            .map(|_| ())
            .map_err(|e| e.to_string());
    }
    #[cfg(target_os = "macos")]
    {
        return std::process::Command::new("open")
            .args(["-a", "Terminal"])
            .arg(dir)
            .spawn()
            .map(|_| ())
            .map_err(|e| e.to_string());
    }
    #[cfg(not(any(windows, target_os = "macos")))]
    {
        for t in [
            "x-terminal-emulator",
            "gnome-terminal",
            "konsole",
            "xfce4-terminal",
            "xterm",
        ] {
            if std::process::Command::new(t)
                .current_dir(dir)
                .spawn()
                .is_ok()
            {
                return Ok(());
            }
        }
        Err("nenhum terminal encontrado".into())
    }
}

fn terminal_button_label() -> &'static str {
    if cfg!(windows) {
        "Abrir PowerShell"
    } else if cfg!(target_os = "macos") {
        "Abrir Terminal"
    } else {
        "Abrir bash"
    }
}

impl AlphaApp {
    // ───────────────────────────── Estrutura da janela ─────────────────────────────

    pub(super) fn layout(&mut self, ui: &mut egui::Ui) {
        // Mesmo esqueleto do PneumaCAD: barra de cima com logo e abas de projeto sempre; faixa de
        // ferramentas, painel de baixo e barra de estado só com um projeto aberto na aba.
        let start = self.on_start();
        // Barra única no topo, no lugar da barra de título do Windows (ver titlebar.rs).
        egui::Panel::top("cabecalho")
            .exact_size(48.0)
            .show_separator_line(false)
            .frame(egui::Frame::new().fill(chrome::CHROME))
            .show(ui, |ui| {
                look::hline_at(ui.painter(), ui.max_rect(), true, chrome::RIBBON_LINE);
                self.header(ui);
            });
        if self.update_banner_visible() {
            egui::Panel::top("atualizacao")
                .exact_size(34.0)
                .show_separator_line(false)
                .frame(egui::Frame::new().fill(hex(0x1d1212)))
                .show(ui, |ui| {
                    look::hline_at(ui.painter(), ui.max_rect(), true, hex(0x3a1c1c));
                    self.update_banner(ui);
                });
        }
        if !start {
            egui::Panel::top("faixa")
                .exact_size(60.0)
                .show_separator_line(false)
                .frame(egui::Frame::new().fill(chrome::RIBBON))
                .show(ui, |ui| {
                    look::hline_at(ui.painter(), ui.max_rect(), true, chrome::RIBBON_LINE);
                    self.strip(ui);
                });
            egui::Panel::bottom("estado")
                .exact_size(26.0)
                .show_separator_line(false)
                .frame(
                    egui::Frame::new()
                        .fill(chrome::STATUS)
                        .inner_margin(egui::Margin::symmetric(10, 2)),
                )
                .show(ui, |ui| {
                    look::hline_at(
                        ui.painter(),
                        ui.max_rect().expand2(vec2(10.0, 2.0)),
                        false,
                        chrome::RIBBON_LINE,
                    );
                    self.status_bar(ui);
                });
        }
        if self.show_bottom && !start {
            egui::Panel::bottom("bottom")
                .resizable(true)
                .default_size(200.0)
                .size_range(80.0..=600.0)
                .show_separator_line(false)
                .frame(egui::Frame::new().fill(BG_BOTTOM))
                .show(ui, |ui| {
                    if std::env::var_os("ALPHA_PANEL_LOG").is_some() {
                        eprintln!(
                            "PANEL h={} tab={:?}",
                            ui.max_rect().height(),
                            self.bottom_tab
                        );
                    }
                    self.bottom_panel(ui)
                });
        }
        if self.ai_open && !start {
            egui::Panel::right("ai_panel")
                .resizable(true)
                .default_size(380.0)
                .min_size(290.0)
                .show_separator_line(false)
                .frame(egui::Frame::new().fill(BG_SIDEBAR))
                .show(ui, |ui| {
                    look::vline_at(ui.painter(), ui.max_rect(), false, BORDER_MID);
                    self.ai_panel(ui)
                });
        }
        egui::CentralPanel::default()
            .frame(egui::Frame::new().fill(BG_EDITOR))
            .show(ui, |ui| self.central(ui));
        let ctx = ui.ctx().clone();
        self.small_dialogs(&ctx);
    }

    // ───────────────────────────── Menus (menubar.py) ─────────────────────────────

    pub(super) fn menu_arquivo(&mut self, ui: &mut egui::Ui) {
        if look::menu_item(ui, "Novo Projeto...", "Ctrl+N").clicked() {
            self.open_wizard();
            ui.close();
        }
        if look::menu_item(ui, "Início (seus projetos)", "Ctrl+B").clicked() {
            self.go_home();
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Novo arquivo no projeto...", "").clicked() {
            self.new_file_open = true;
            self.new_file_name.clear();
            ui.close();
        }
        if look::menu_item(ui, "Abrir projeto .alf...", "Ctrl+Shift+O").clicked() {
            self.open_project_dialog();
            ui.close();
        }
        if look::menu_item(ui, "Abrir arquivo...", "Ctrl+O").clicked() {
            self.open_dialog();
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Salvar", "Ctrl+S").clicked() {
            let i = self.active;
            self.save_doc(i);
            ui.close();
        }
        if look::menu_item(ui, "Salvar tudo", "Ctrl+Shift+S").clicked() {
            self.save_all();
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Fechar aba", "Ctrl+W").clicked() {
            let i = self.active;
            self.close_tab(i, false);
            ui.close();
        }
    }

    pub(super) fn menu_editar(&mut self, ui: &mut egui::Ui) {
        if look::menu_item(ui, "Desfazer", "Ctrl+Z").clicked() {
            self.undo_redo(ui.ctx(), true);
            ui.close();
        }
        if look::menu_item(ui, "Refazer", "Ctrl+Y").clicked() {
            self.undo_redo(ui.ctx(), false);
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Selecionar tudo", "Ctrl+A").clicked() {
            if let Some(d) = self.docs.get_mut(self.active) {
                d.set_sel = Some((0, d.text.chars().count()));
            }
            ui.close();
        }
        if look::menu_item(ui, "Localizar", "Ctrl+F").clicked() {
            self.find_open = true;
            self.find_focus = true;
            ui.close();
        }
    }

    pub(super) fn menu_debug(&mut self, ui: &mut egui::Ui) {
        if look::menu_item(ui, "Executar script", "Ctrl+E").clicked() {
            self.cmd_run();
            ui.close();
        }
        if look::menu_item(ui, "Parar execução", "").clicked() {
            self.cmd_stop();
            ui.close();
        }
        ui.separator();
        ui.menu_button(RichText::new("Templates").size(12.0), |ui| {
            look::menu_style(ui);
            self.templates_menu(ui);
        });
        ui.separator();
        if look::menu_item(ui, "Depurar (pdb)...", "F6").clicked() {
            self.debug_start();
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Instalar black + pyflakes (pip)", "").clicked() {
            self.install_black_pyflakes();
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Upload .hex → PIC18F4550...", "Ctrl+U").clicked() {
            self.cmd_upload_hex();
            ui.close();
        }
        if look::menu_item(ui, "Reiniciar PIC (sem gravar)", "").clicked() {
            self.cmd_pic_reboot();
            ui.close();
        }
        if look::menu_item(ui, "Verificar ferramentas PIC18 (XC8/pk2cmd)", "").clicked() {
            self.tools_open = true;
            ui.close();
        }
        // Acréscimos da versão em Rust, no mesmo estilo.
        ui.separator();
        if look::menu_item(ui, "Mover sketch .ino para pasta própria", "").clicked() {
            self.fix_sketch();
            ui.close();
        }
        if ui
            .checkbox(
                &mut self.settings.fpga_flash,
                RichText::new("FPGA: gravar na flash (senão, só SRAM)").size(12.0),
            )
            .changed()
        {
            self.settings.save();
        }
    }

    /// Janela "Controle de versões": começar, salvar versões, ligar ao GitHub, enviar e receber.
    fn git_window(&mut self, ctx: &egui::Context) {
        let mut open = true;
        let mut run: Option<&'static str> = None;
        let busy = self.running.is_some();
        egui::Window::new("Controle de versões")
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .default_width(460.0)
            .show(ctx, |ui| {
                let Some(dir) = self.settings.project_dir.clone() else {
                    ui.label("Abra um projeto para controlar as versões dele.");
                    return;
                };
                ui.label(RichText::new(project::location(&dir).display().to_string()).size(11.0).color(TEXT_DIM));
                ui.add_space(6.0);
                if !self.git.installed {
                    ui.label("O Git não está instalado. Instale o Git para Windows (git-scm.com) e abra a IDE de novo.");
                    return;
                }
                if !self.git.repo {
                    ui.label("Este projeto ainda não tem controle de versões. O histórico fica guardado dentro do próprio .alf e a pasta build/ fica de fora.");
                    ui.add_space(6.0);
                    if ui.add_enabled(!busy, egui::Button::new("Começar o controle de versões")).clicked() {
                        run = Some("init");
                    }
                    return;
                }
                ui.horizontal(|ui| {
                    if !self.git.branch.is_empty() {
                        ui.label(RichText::new(format!("Ramo: {}", self.git.branch)).size(11.5));
                        ui.add_space(8.0);
                    }
                    for (k, l) in [("status", "Status"), ("log", "Histórico"), ("diff", "Diferenças")] {
                        if ui.add_enabled(!busy, egui::Button::new(l)).clicked() {
                            run = Some(k);
                        }
                    }
                });
                ui.separator();
                if !self.git.identity {
                    ui.label("Quem assina as versões (fica gravado só neste projeto):");
                    ui.horizontal(|ui| {
                        ui.add(egui::TextEdit::singleline(&mut self.git.name).desired_width(150.0).hint_text("Nome"));
                        ui.add(egui::TextEdit::singleline(&mut self.git.email).desired_width(190.0).hint_text("e-mail"));
                        if ui.add_enabled(!busy, egui::Button::new("Gravar")).clicked() {
                            run = Some("identity");
                        }
                    });
                    ui.separator();
                }
                ui.label("O que mudou nesta versão");
                ui.horizontal(|ui| {
                    ui.add(egui::TextEdit::singleline(&mut self.git.message).desired_width(320.0).hint_text("ex.: LED pisca a cada 500 ms"));
                    if ui.add_enabled(!busy && self.git.identity, egui::Button::new("Salvar versão")).on_hover_text("git add -A e git commit").clicked() {
                        run = Some("commit");
                    }
                });
                ui.separator();
                ui.label("Repositório no GitHub (ou outro servidor)");
                ui.horizontal(|ui| {
                    ui.add(egui::TextEdit::singleline(&mut self.git.remote_text).desired_width(320.0).hint_text("https://github.com/usuario/projeto.git"));
                    let changed = self.git.remote_text.trim() != self.git.origin;
                    if ui.add_enabled(!busy && changed, egui::Button::new("Gravar endereço")).clicked() {
                        run = Some("remote");
                    }
                });
                ui.horizontal(|ui| {
                    let has = !self.git.origin.is_empty();
                    if ui.add_enabled(!busy && has, egui::Button::new("Enviar")).on_hover_text("git push").clicked() {
                        run = Some("push");
                    }
                    if ui.add_enabled(!busy && has, egui::Button::new("Receber")).on_hover_text("git pull --ff-only").clicked() {
                        run = Some("pull");
                    }
                    if !has {
                        ui.label(RichText::new("Grave o endereço para enviar e receber.").size(11.0).color(TEXT_DIM));
                    }
                });
                ui.add_space(4.0);
                ui.label(RichText::new("O resultado aparece no Terminal. Se o GitHub pedir login, o Git abre a janela dele.").size(11.0).color(TEXT_DIM));
            });
        if let Some(k) = run {
            self.cmd_git(k);
        }
        self.git_open = open;
    }

    /// Janela "Ligação com o EletroSim": qual esquema abrir e qual microcontrolador recebe o
    /// firmware. Fica gravado no `projeto.json` do .alf.
    fn eletrosim_window(&mut self, ctx: &egui::Context) {
        let mut open = true;
        let mut save = false;
        let mut cancel = false;
        let mut query = false;
        let dir = self.settings.project_dir.clone();
        egui::Window::new("Ligação com o EletroSim")
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .default_width(440.0)
            .show(ctx, |ui| {
                ui.label(
                    RichText::new("O botão Simular (Ctrl+Shift+E) compila, manda o firmware para o EletroSim e começa a simular. Recompilar reinicia a simulação sozinha.")
                        .size(11.0)
                        .color(TEXT_DIM),
                );
                ui.add_space(8.0);
                ui.label("Esquema do EletroSim (.esim)");
                ui.horizontal(|ui| {
                    ui.add(egui::TextEdit::singleline(&mut self.esim.esquema).desired_width(300.0).hint_text("vazio: usa o esquema aberto no EletroSim"));
                    if ui.button("Escolher...").clicked() {
                        let mut d = rfd::FileDialog::new().add_filter("Esquema do EletroSim", &["esim"]);
                        if let Some(p) = dir.as_ref().and_then(|d| project::location(d).parent().map(Path::to_path_buf)) {
                            d = d.set_directory(p);
                        }
                        if let Some(p) = d.pick_file() {
                            self.esim.esquema = p.display().to_string();
                        }
                    }
                });
                ui.add_space(6.0);
                ui.label("Microcontrolador do esquema (ref)");
                ui.horizontal(|ui| {
                    ui.add(egui::TextEdit::singleline(&mut self.esim.referencia).desired_width(80.0).hint_text("U1"));
                    if ui.button("Consultar o EletroSim").on_hover_text("Lista os microcontroladores do esquema aberto no EletroSim").clicked() {
                        query = true;
                    }
                });
                if !self.esim.mcus.is_empty() {
                    ui.horizontal_wrapped(|ui| {
                        for (r, peca) in self.esim.mcus.clone() {
                            if ui.selectable_label(self.esim.referencia == r, format!("{r} · {peca}")).clicked() {
                                self.esim.referencia = r;
                            }
                        }
                    });
                }
                if !self.esim.status.is_empty() {
                    ui.label(RichText::new(&self.esim.status).size(11.0).color(TEXT_DIM));
                }
                ui.label(RichText::new("Vazio: vale o único microcontrolador do esquema.").size(11.0).color(TEXT_DIM));
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if ui.button("Gravar no projeto").clicked() {
                        save = true;
                    }
                    if ui.button("Cancelar").clicked() {
                        cancel = true;
                    }
                });
            });
        if query {
            match eletrosim::status() {
                Ok((esquema, mcus)) => {
                    self.esim.status = match (&esquema, mcus.len()) {
                        (_, 0) => "O esquema aberto no EletroSim não tem microcontrolador.".into(),
                        (Some(e), n) => format!("{n} microcontrolador(es) em {e}."),
                        (None, n) => format!("{n} microcontrolador(es) no esquema aberto."),
                    };
                    if self.esim.esquema.trim().is_empty() {
                        if let Some(e) = esquema {
                            self.esim.esquema = e;
                        }
                    }
                    if self.esim.referencia.trim().is_empty() {
                        if let [(r, _)] = mcus.as_slice() {
                            self.esim.referencia = r.clone();
                        }
                    }
                    self.esim.mcus = mcus;
                }
                Err(e) => self.esim.status = e,
            }
        }
        if save {
            self.save_eletrosim_link();
        }
        if save || cancel || !open {
            self.esim.open = false;
        }
    }

    pub(super) fn menu_ferramentas(&mut self, ui: &mut egui::Ui) {
        if look::menu_item(ui, "Autoformatação", "Ctrl+T").clicked() {
            self.cmd_format();
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Gerenciador de Bibliotecas...", "Ctrl+Shift+I").clicked() {
            self.libs_open = true;
            ui.close();
        }
        ui.menu_button(RichText::new("Adicionar biblioteca").size(12.0), |ui| {
            look::menu_style(ui);
            self.menu_add_library(ui);
        });
        if look::menu_item(ui, "Gerenciador de Placas...", "Ctrl+Shift+B").clicked() {
            self.open_board_manager();
            ui.close();
        }
        if look::menu_item(ui, "Monitor serial", "Ctrl+Shift+M").clicked() {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Serial;
            ui.close();
        }
        if look::menu_item(ui, "Plotter serial", "").clicked() {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Plotter;
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Simular no EletroSim", "Ctrl+Shift+E").clicked() {
            self.cmd_simulate();
            ui.close();
        }
        if look::menu_item(ui, "Ligação com o EletroSim...", "").clicked() {
            self.open_eletrosim_link();
            ui.close();
        }
        ui.separator();
        if look::menu_item(ui, "Assistente local (Qwen)", "Ctrl+Alt+A").clicked() {
            self.ai_open = !self.ai_open;
            ui.close();
        }
        // Acréscimos da versão em Rust.
        ui.separator();
        if self.cardputer_visible()
            && look::menu_item(ui, "Cardputer (USB-C)", "Ctrl+Shift+K").clicked()
        {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Cardputer;
            ui.close();
        }
        if look::menu_item(ui, terminal_button_label(), "").clicked() {
            self.open_project_terminal();
            ui.close();
        }
        if look::menu_item(ui, "Log da IDE", "").clicked() {
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Log;
            ui.close();
        }
        if look::menu_item(ui, "Gerar relatório de erro", "").clicked() {
            self.make_report(ui.ctx());
            ui.close();
        }
        if look::menu_item(ui, "Tela cheia", "F11").clicked() {
            toggle_fullscreen(ui.ctx());
            ui.close();
        }
    }

    pub(super) fn templates_menu(&mut self, ui: &mut egui::Ui) {
        for (group, items) in TEMPLATE_MENU {
            ui.menu_button(RichText::new(*group).size(12.0), |ui| {
                look::menu_style(ui);
                for (label, key) in *items {
                    if look::menu_item(ui, label, "").clicked() {
                        self.open_template(key, label);
                        ui.close();
                    }
                }
            });
        }
    }

    pub(super) fn menu_add_library(&mut self, ui: &mut egui::Ui) {
        let python = self
            .active_doc()
            .map(|d| d.syntax == Syntax::Python)
            .unwrap_or(self.board().default_lang == Lang::Python);
        let platform = libraries::platform_for(&self.settings.board_id, python);
        let Some(pl) = platform else {
            ui.add_enabled(
                false,
                egui::Button::new(
                    RichText::new("Sem bibliotecas para a placa/linguagem atual").size(12.0),
                ),
            );
            return;
        };
        ui.add_enabled(
            false,
            egui::Button::new(RichText::new(pl.title()).size(12.0)),
        );
        ui.separator();
        // (texto do menu, linha a inserir no código)
        let items: Vec<(String, String)> = match pl {
            Platform::Pic18Xc8 => libraries::pic18_list()
                .into_iter()
                .filter(|l| !l.include.is_empty())
                .map(|l| {
                    (
                        if l.version.is_empty() {
                            l.name.clone()
                        } else {
                            format!("{}  ({})", l.name, l.version)
                        },
                        l.include.clone(),
                    )
                })
                .collect(),
            Platform::Arduino => self
                .arduino_installed_libs()
                .into_iter()
                .map(|l| (format!("{}  ({})", l.name, l.version), l.include))
                .collect(),
            Platform::MicroPython => libraries::micropython_list()
                .iter()
                .map(|p| {
                    let m = libraries::module_name(p);
                    (m.clone(), format!("import {m}"))
                })
                .collect(),
        };
        if items.is_empty() {
            ui.add_enabled(
                false,
                egui::Button::new(RichText::new("Nenhuma biblioteca instalada").size(12.0)),
            );
        }
        for (txt, line) in items {
            if look::menu_item(ui, &txt, "").clicked() {
                self.insert_include(&line);
                ui.close();
            }
        }
        ui.separator();
        if look::menu_item(ui, "Gerenciar bibliotecas...", "Ctrl+Shift+I").clicked() {
            self.libs_open = true;
            ui.close();
        }
        if look::menu_item(ui, "Instalar de um .zip...", "").clicked() {
            self.install_library_manual(false);
            ui.close();
        }
        if look::menu_item(ui, "Instalar de uma pasta...", "").clicked() {
            self.install_library_manual(true);
            ui.close();
        }
    }

    pub(super) fn undo_redo(&mut self, ctx: &egui::Context, undo: bool) {
        let Some(d) = self.docs.get_mut(self.active) else {
            return;
        };
        let id = d.editor_id();
        let Some(mut st) = TextEdit::load_state(ctx, id) else {
            return;
        };
        let mut u = st.undoer();
        let cur = (st.cursor.char_range().unwrap_or_default(), d.text.clone());
        let step = if undo {
            u.undo(&cur).cloned()
        } else {
            u.redo(&cur).cloned()
        };
        if let Some((range, text)) = step {
            d.text = text;
            st.cursor.set_char_range(Some(range));
        }
        st.set_undoer(u);
        TextEdit::store_state(ctx, id, st);
        ctx.memory_mut(|m| m.request_focus(id));
    }

    fn project_dir_or_root(&self) -> PathBuf {
        self.settings
            .project_dir
            .clone()
            .filter(|p| p.is_dir())
            .unwrap_or_else(paths::projects_root)
    }

    /// Debug ▸ Templates: grava o template na pasta do projeto e abre (como _cmd_open_template).
    fn open_template(&mut self, key: &str, label: &str) {
        let Some(t) = alpha_ide::core::templates::get(key) else {
            return;
        };
        let dir = self.project_dir_or_root();
        let path = dir.join(t.file);
        if path.exists()
            && std::fs::read_to_string(&path)
                .map(|s| s != t.code)
                .unwrap_or(true)
        {
            // Não apaga trabalho: se já existe um arquivo diferente com esse nome, só abre.
            self.log(
                format!(
                    "{} já existe em {}; abri o arquivo existente.",
                    t.file,
                    dir.display()
                ),
                Kind::Warn,
            );
            self.open_path(&path);
            return;
        }
        let _ = std::fs::create_dir_all(&dir);
        match std::fs::write(&path, t.code) {
            Ok(_) => {
                self.open_path(&path);
                self.log(format!("Template '{label}' aberto em {}", t.file), Kind::Ok);
            }
            Err(e) => self.log(
                format!("Não consegui criar {}: {e}", path.display()),
                Kind::Err,
            ),
        }
    }

    /// Debug ▸ Instalar black + pyflakes (pip), na venv de ferramentas da IDE.
    fn install_black_pyflakes(&mut self) {
        let bin = paths::tools_venv_bin();
        let venv = bin
            .parent()
            .map(Path::to_path_buf)
            .unwrap_or_else(|| bin.clone());
        let py = bin.join(if cfg!(windows) {
            "python.exe"
        } else {
            "python"
        });
        let mut steps = vec![];
        if !py.is_file() {
            steps.push(
                Step::new(
                    tools::python_exe(),
                    vec!["-m".into(), "venv".into(), venv.display().to_string()],
                )
                .timeout(300),
            );
        }
        steps.push(
            Step::new(
                py.display().to_string(),
                vec![
                    "-m".into(),
                    "pip".into(),
                    "install".into(),
                    "black".into(),
                    "pyflakes".into(),
                ],
            )
            .timeout(600),
        );
        self.show_bottom = true;
        self.bottom_tab = BottomTab::Terminal;
        self.log("$ pip install black pyflakes", Kind::Info);
        self.start_steps(steps, "pip".into(), "black e pyflakes instalados.".into());
    }

    // ───────────────────────────── Barra de ferramentas (toolbar.py) ─────────────────────────────

    // ───────────────────────────── Barra de status (statusbar.py) ─────────────────────────────

    pub(super) fn port_menu(&mut self, ui: &mut egui::Ui) {
        look::menu_style(ui);
        let ports = self.det.ports.clone();
        if ports.is_empty() {
            ui.add_enabled(
                false,
                egui::Button::new(RichText::new("Nenhuma porta serial").size(12.0)),
            );
        }
        for p in ports {
            let txt = format!(
                "{}{}  {}",
                if self.port.as_deref() == Some(&p.name) {
                    "● "
                } else {
                    ""
                },
                p.name,
                p.desc
            );
            if look::menu_item(ui, &txt, "").clicked() {
                self.port = Some(p.name.clone());
                ui.close();
            }
        }
    }

    // ───────────────────────────── Projetos ─────────────────────────────

    /// Nome e caminho dos projetos da pasta de projetos (para a caixa de comando).
    pub(super) fn project_list(&mut self) -> Vec<(String, PathBuf)> {
        let refresh = self.sketch_cache.as_ref().is_none_or(|(t, _)| t.elapsed() > Duration::from_secs(3));
        if refresh {
            self.sketch_cache = Some((Instant::now(), scan_sketchbook()));
        }
        self.sketch_cache.as_ref().map(|c| c.1.iter().map(|it| (it.name.clone(), it.path.clone())).collect()).unwrap_or_default()
    }

    fn open_project(&mut self, it: &SketchItem) {
        let p = it.path.clone();
        self.open_alf(&p);
    }

    // ───────────────────────────── Área central ─────────────────────────────

    fn central(&mut self, ui: &mut egui::Ui) {
        if self.on_start() {
            self.gallery(ui);
            return;
        }
        if self.docs.is_empty() {
            ui.centered_and_justified(|ui| {
                ui.label(RichText::new("Nenhum arquivo aberto neste projeto.\nUse Novo arquivo ou Abrir arquivo na faixa acima.").size(13.0).color(TEXT_66));
            });
            return;
        }
        ui.spacing_mut().item_spacing = Vec2::ZERO;
        self.tab_bar(ui);
        if self.find_open {
            self.find_bar(ui);
        }
        let is_hex = self
            .active_doc()
            .and_then(|d| d.path.as_ref())
            .is_some_and(|p| p.extension().is_some_and(|e| e.eq_ignore_ascii_case("hex")));
        if is_hex {
            let (r, _) = ui.allocate_exact_size(vec2(ui.available_width(), 28.0), Sense::hover());
            let p = ui.painter();
            p.rect_filled(r, 0.0, hex(0x1a1e1a));
            look::hline_at(p, r, true, hex(0x2a3a2a));
            p.text(
                pos2(r.min.x, r.center().y),
                egui::Align2::LEFT_CENTER,
                "  ⚠  Arquivo binário compilado (.hex) — somente visualização.  Edição, formatação e depuração desativadas.",
                FontId::proportional(11.0),
                hex(0x6a8a6a),
            );
        }
        self.editor(ui, is_hex);
    }

    /// Tela de início em galeria de cards, como no PneumaCAD e no EletroSim: "Novo projeto" e um card
    /// por projeto da pasta de projetos, com o começo do código e a placa.
    fn gallery(&mut self, ui: &mut egui::Ui) {
        let area = ui.max_rect();
        ui.painter().rect_filled(area, 0.0, BG_APP);
        let refresh = self
            .sketch_cache
            .as_ref()
            .is_none_or(|(t, _)| t.elapsed() > Duration::from_secs(3));
        if refresh {
            self.sketch_cache = Some((Instant::now(), scan_sketchbook()));
        }
        let all = self
            .sketch_cache
            .as_ref()
            .map(|c| c.1.clone())
            .unwrap_or_default();
        let filter = self.sketch_filter.trim().to_lowercase();
        let items: Vec<SketchItem> = all
            .iter()
            .filter(|i| {
                filter.is_empty()
                    || i.name.to_lowercase().contains(&filter)
                    || i.board.to_lowercase().contains(&filter)
            })
            .cloned()
            .collect();
        let logo = self.logo_tex.clone();
        let alf = self.alf_tex.clone();
        let mut open: Option<SketchItem> = None;
        let mut action: Option<(u8, SketchItem)> = None;
        let inner = area.shrink2(vec2(36.0, 28.0));
        ui.scope_builder(
            UiBuilder::new()
                .max_rect(inner)
                .layout(Layout::top_down(Align::Min)),
            |ui| {
                ui.spacing_mut().item_spacing = vec2(0.0, 0.0);
                // Cabeçalho: logo, título, busca e "Abrir arquivo…"
                ui.allocate_ui_with_layout(
                    vec2(ui.available_width(), 44.0),
                    Layout::left_to_right(Align::Center),
                    |ui| {
                        ui.spacing_mut().item_spacing.x = 14.0;
                        ui.add(egui::Image::new(&logo).fit_to_exact_size(vec2(40.0, 40.0)));
                        ui.label(
                            RichText::new("Seus projetos")
                                .font(look::bold(24.0))
                                .color(hex(0xeeeeee)),
                        );
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            let b = ui.add(
                                egui::Button::new(
                                    RichText::new("Abrir arquivo…").size(13.0).color(TEXT_DD),
                                )
                                .fill(hex(0x1e1e1e))
                                .stroke(Stroke::new(1.0, hex(0x333333)))
                                .corner_radius(8.0)
                                .min_size(vec2(0.0, 36.0)),
                            );
                            if b.on_hover_text("Arquivos de código soltos (Ctrl+O)")
                                .clicked()
                            {
                                self.open_dialog();
                            }
                            let b = ui.add(
                                egui::Button::new(
                                    RichText::new("Abrir projeto…").size(13.0).color(TEXT_DD),
                                )
                                .fill(hex(0x1e1e1e))
                                .stroke(Stroke::new(1.0, hex(0x333333)))
                                .corner_radius(8.0)
                                .min_size(vec2(0.0, 36.0)),
                            );
                            if b.on_hover_text("Uma pasta .alf de outro lugar (Ctrl+Shift+O)")
                                .clicked()
                            {
                                self.open_project_dialog();
                            }
                            egui::Frame::new()
                                .fill(hex(0x161616))
                                .stroke(Stroke::new(1.0, hex(0x333333)))
                                .corner_radius(8.0)
                                .inner_margin(egui::Margin::symmetric(10, 8))
                                .show(ui, |ui| {
                                    ui.set_width(278.0);
                                    ui.with_layout(Layout::left_to_right(Align::Center), |ui| {
                                        ui.spacing_mut().item_spacing.x = 0.0;
                                        let (r, _) = ui
                                            .allocate_exact_size(vec2(15.0, 15.0), Sense::hover());
                                        let c = r.center() - vec2(1.5, 1.5);
                                        ui.painter().circle_stroke(
                                            c,
                                            5.0,
                                            Stroke::new(1.6, TEXT_99),
                                        );
                                        ui.painter().line_segment(
                                            [c + vec2(3.6, 3.6), c + vec2(7.0, 7.0)],
                                            Stroke::new(1.6, TEXT_99),
                                        );
                                        ui.add_space(8.0);
                                        ui.add(
                                            TextEdit::singleline(&mut self.sketch_filter)
                                                .hint_text(
                                                    RichText::new("Procurar projeto")
                                                        .color(TEXT_66),
                                                )
                                                .font(FontId::proportional(13.0))
                                                .text_color(TEXT_DD)
                                                .frame(egui::Frame::NONE)
                                                .desired_width(f32::INFINITY),
                                        );
                                    });
                                });
                        });
                    },
                );
                ui.add_space(22.0);
                // Grade de até 4 colunas, cards de 196 px
                const GAP: f32 = 18.0;
                const CARD_H: f32 = 196.0;
                egui::ScrollArea::vertical()
                    .id_salt("galeria")
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        let avail = ui.available_width() - 12.0;
                        let cols = (((avail + GAP) / (210.0 + GAP)).floor() as usize).clamp(1, 4);
                        let card_w = (avail - GAP * (cols as f32 - 1.0)) / cols as f32;
                        let total = items.len() + 1;
                        for row in 0..total.div_ceil(cols) {
                            ui.horizontal(|ui| {
                                ui.spacing_mut().item_spacing.x = GAP;
                                for i in row * cols..((row + 1) * cols).min(total) {
                                    let (rect, resp) = ui
                                        .allocate_exact_size(vec2(card_w, CARD_H), Sense::click());
                                    let resp = resp.on_hover_cursor(egui::CursorIcon::PointingHand);
                                    if i == 0 {
                                        new_card(ui.painter(), rect, resp.hovered());
                                        if resp
                                            .on_hover_text("Escolher placa e linguagem (Ctrl+N)")
                                            .clicked()
                                        {
                                            self.open_wizard();
                                        }
                                        continue;
                                    }
                                    let it = &items[i - 1];
                                    project_card(ui, rect, resp.hovered(), it, &alf);
                                    let resp = resp.on_hover_text(it.path.display().to_string());
                                    if resp.clicked() {
                                        open = Some(it.clone());
                                    }
                                    resp.context_menu(|ui| {
                                        look::menu_style(ui);
                                        for (k, label) in [
                                            (0u8, "Abrir"),
                                            (1, "Duplicar pasta"),
                                            (3, "Abrir terminal na pasta"),
                                        ] {
                                            if look::menu_item(ui, label, "").clicked() {
                                                action = Some((k, it.clone()));
                                                ui.close();
                                            }
                                        }
                                        ui.separator();
                                        if look::menu_item(ui, "Excluir pasta inteira", "")
                                            .clicked()
                                        {
                                            action = Some((2, it.clone()));
                                            ui.close();
                                        }
                                    });
                                }
                            });
                            ui.add_space(GAP);
                        }
                        if items.is_empty() && !all.is_empty() {
                            ui.label(
                                RichText::new("Nenhum projeto com esse nome.")
                                    .size(12.5)
                                    .color(TEXT_99),
                            );
                        } else if all.is_empty() {
                            ui.label(
                                RichText::new(format!(
                                    "Os projetos criados aqui ficam em {} e aparecem nesta tela.",
                                    paths::projects_root().display()
                                ))
                                .size(12.5)
                                .color(TEXT_99),
                            );
                        }
                    });
            },
        );
        match action {
            Some((0, it)) => open = Some(it),
            Some((1, it)) => {
                let dest = it.path.with_file_name(format!("{}_copia.alf", it.name));
                match copy_dir(&it.path, &dest) {
                    Ok(_) => self.log(format!("Pasta duplicada: {}", dest.display()), Kind::Ok),
                    Err(e) => {
                        self.log(format!("Não consegui duplicar {}: {e}", it.name), Kind::Err)
                    }
                }
                self.sketch_cache = None;
            }
            Some((3, it)) => {
                if let Err(e) = open_system_terminal(&it.path) {
                    self.log(format!("Não consegui abrir o terminal: {e}"), Kind::Err);
                }
            }
            Some((_, it)) => self.confirm = Some(Confirm::DeleteProject(it.path)),
            None => {}
        }
        if let Some(it) = open {
            self.open_project(&it);
        }
    }

    /// Abre o terminal do sistema na pasta do projeto atual (antes ficava no rodapé do Sketchbook).
    pub(super) fn open_project_terminal(&mut self) {
        let dir = self
            .settings
            .project_dir
            .clone()
            .or_else(|| self.sketch_sel.clone())
            .unwrap_or_else(paths::projects_root);
        if let Err(e) = open_system_terminal(&dir) {
            self.log(format!("Não consegui abrir o terminal: {e}"), Kind::Err);
        }
    }

    fn tab_bar(&mut self, ui: &mut egui::Ui) {
        let (bar, _) = ui.allocate_exact_size(vec2(ui.available_width(), 28.0), Sense::hover());
        ui.painter().rect_filled(bar, 0.0, BG_TABBAR);
        let font = FontId::monospace(13.3);
        let mut x = bar.min.x;
        let mut select = None;
        let mut close = None;
        let painter = ui.painter().with_clip_rect(bar);
        for (i, d) in self.docs.iter().enumerate() {
            let active = i == self.active;
            let title = format!("{}{}", d.title(), if d.dirty() { " ●" } else { "" });
            let g =
                painter.layout_no_wrap(title, font.clone(), if active { TEXT_DD } else { TEXT_66 });
            let w = 12.0 + g.size().x + 6.0 + 14.0 + 8.0;
            let rect = Rect::from_min_size(pos2(x, bar.min.y), vec2(w, 27.0));
            let resp = ui.interact(
                rect.intersect(bar),
                ui.scope_id().with(("tab", d.uid)),
                Sense::click(),
            );
            painter.rect_filled(rect, 0.0, if active { BG_EDITOR } else { BG_TABBAR });
            if active {
                painter.rect_filled(Rect::from_min_size(rect.min, vec2(w, 1.5)), 0.0, ACCENT);
            }
            painter.vline(
                rect.max.x - 0.5,
                rect.y_range(),
                Stroke::new(1.0, hex(0x1e1e1e)),
            );
            painter.galley(
                pos2(x + 12.0, rect.center().y - g.size().y / 2.0),
                g.clone(),
                TEXT_DD,
            );
            let cr = Rect::from_center_size(
                pos2(x + 12.0 + g.size().x + 6.0 + 7.0, rect.center().y),
                Vec2::splat(14.0),
            );
            let cresp = ui.interact(
                cr.intersect(bar),
                ui.scope_id().with(("tab_x", d.uid)),
                Sense::click(),
            );
            let xc = if cresp.hovered() {
                painter.rect_filled(cr, 2.0, hex(0x333333));
                hex(0xcccccc)
            } else {
                hex(0x444444)
            };
            painter.text(
                cr.center(),
                egui::Align2::CENTER_CENTER,
                "✕",
                FontId::proportional(10.0),
                xc,
            );
            if cresp.clicked() || resp.middle_clicked() {
                close = Some(i);
            } else if resp.clicked() {
                select = Some(i);
            }
            x += w;
        }
        ui.painter()
            .hline(bar.x_range(), bar.max.y - 0.5, Stroke::new(1.0, BORDER_MID));
        if let Some(i) = select {
            self.active = i;
            self.completion = None;
        }
        if let Some(i) = close {
            self.close_tab(i, false);
        }
    }

    fn find_bar(&mut self, ui: &mut egui::Ui) {
        let (r, _) = ui.allocate_exact_size(vec2(ui.available_width(), 40.0), Sense::hover());
        let p = ui.painter();
        p.rect_filled(r, 0.0, hex(0x1e1e1e));
        look::hline_at(p, r, false, BORDER);
        look::hline_at(p, r, true, hex(0x1a1a1a));
        let count = self
            .active_doc()
            .map(|d| edit::find_all(&d.text, &self.find_text, self.find_case).len())
            .unwrap_or(0);
        ui.scope_builder(
            UiBuilder::new()
                .max_rect(r.shrink2(vec2(10.0, 6.0)))
                .layout(Layout::left_to_right(Align::Center)),
            |ui| {
                ui.spacing_mut().item_spacing.x = 6.0;
                let small = |ui: &mut egui::Ui, t: &str| {
                    ui.add(egui::Button::new(RichText::new(t).size(11.0)).min_size(vec2(0.0, 24.0)))
                };
                ui.label(RichText::new("Buscar:").size(11.0).color(TEXT_DIM));
                let r = ui.add(field(
                    &mut self.find_text,
                    "Localizar...",
                    180.0,
                    12.0,
                    TEXT_MAIN,
                    hex(0x2a2a2a),
                    4,
                ));
                if self.find_focus {
                    r.request_focus();
                    self.find_focus = false;
                }
                if r.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter)) {
                    let back = ui.input(|i| i.modifiers.shift);
                    self.find_next(!back);
                    r.request_focus();
                }
                if small(ui, "←").clicked() {
                    self.find_next(false);
                }
                if small(ui, "→").clicked() {
                    self.find_next(true);
                }
                let (info, ic) = if self.find_text.is_empty() {
                    (String::new(), TEXT_66)
                } else if count == 0 {
                    ("Não encontrado".to_string(), hex(0xc04040))
                } else {
                    (format!("{count} ocorrência(s)"), TEXT_66)
                };
                ui.allocate_ui_with_layout(
                    vec2(90.0, 24.0),
                    Layout::left_to_right(Align::Center),
                    |ui| {
                        ui.set_min_width(90.0);
                        ui.label(RichText::new(info).size(10.0).color(ic));
                    },
                );
                ui.add_space(8.0);
                ui.label(RichText::new("Substituir:").size(11.0).color(TEXT_DIM));
                ui.add(field(
                    &mut self.replace_text,
                    "Substituir por...",
                    160.0,
                    12.0,
                    TEXT_MAIN,
                    hex(0x2a2a2a),
                    4,
                ));
                if small(ui, "Substituir").clicked() {
                    self.replace_one();
                }
                if small(ui, "Tudo").clicked() {
                    self.replace_all();
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let x = ui.add(
                        egui::Button::new(RichText::new("✕").size(12.0).color(TEXT_66))
                            .frame(false),
                    );
                    if x.clicked() || ui.input(|i| i.key_pressed(Key::Escape)) {
                        self.find_open = false;
                    }
                });
            },
        );
    }

    // ───────────────────────────── Editor (editor.py) ─────────────────────────────

    fn editor(&mut self, ui: &mut egui::Ui, read_only: bool) {
        let idx = self.active.min(self.docs.len() - 1);
        self.active = idx;
        let ctx = ui.ctx().clone();
        if !read_only {
            self.editor_keys(&ctx, idx);
        }

        let font = FontId::monospace(self.settings.font_size);
        let row_h = ui.fonts_mut(|f| f.row_height(&font));
        let digit_w = ui.fonts_mut(|f| f.glyph_width(&font, '0'));
        let ghost = self
            .ghost
            .as_ref()
            .filter(|g| g.uid == self.docs[idx].uid)
            .map(|g| (g.at, g.text.clone()));
        let d = &mut self.docs[idx];
        let id = d.editor_id();

        if let Some(line) = d.goto_line.take() {
            let c = edit::line_to_char(&d.text, line);
            d.set_sel = Some((c, c));
        }
        if let Some((s, e)) = d.set_sel.take() {
            let mut st = TextEdit::load_state(&ctx, id).unwrap_or_default();
            st.cursor
                .set_char_range(Some(CCursorRange::two(CCursor::new(s), CCursor::new(e))));
            TextEdit::store_state(&ctx, id, st);
            ctx.memory_mut(|m| m.request_focus(id));
        }

        let syntax = d.syntax;
        let mut hl = d.hl.take();
        let fsize = self.settings.font_size;
        let mut layouter = |ui: &egui::Ui, buf: &dyn egui::TextBuffer, _wrap: f32| {
            let text = buf.as_str();
            let h = hash_str(text);
            let job = match &hl {
                Some((hh, fs, job)) if *hh == h && *fs == fsize => job.clone(),
                _ => {
                    let mut job = highlight::layout(text, syntax, font.clone());
                    job.wrap.max_width = f32::INFINITY;
                    hl = Some((h, fsize, job.clone()));
                    job
                }
            };
            ui.fonts_mut(|f| f.layout_job(job))
        };

        let lines = d.text.matches('\n').count() + 1;
        let digits = lines.to_string().len();
        let gutter_w = 20.0 + digit_w * digits as f32;
        let (cur_line, _) = edit::line_col(&d.text, d.cursor.1);
        let err_line = d.error_line;
        let dbg_line = d.debug_line;
        let top_pad = 8.0;
        let mut out_cursor = None;
        let mut galley_info = None;
        egui::ScrollArea::both()
            .id_salt(("editor_scroll", d.uid))
            .auto_shrink([false, false])
            .show(ui, |ui| {
                ui.spacing_mut().item_spacing = Vec2::ZERO;
                ui.horizontal_top(|ui| {
                    let height = (lines as f32 * row_h + top_pad * 2.0).max(ui.available_height());
                    // Números de linha: fundo #191919, #3a3a3a, linha atual #c0c0c0 sobre #242424.
                    let (g, _) = ui.allocate_exact_size(vec2(gutter_w, height), Sense::hover());
                    let gutter_shape = ui.painter().add(egui::Shape::Noop);
                    // Faixa da linha atual / linha com erro, desenhada antes do texto.
                    let band = ui.painter().add(egui::Shape::Noop);
                    let err_band = ui.painter().add(egui::Shape::Noop);
                    let output = TextEdit::multiline(&mut d.text)
                        .id(id)
                        .font(font.clone())
                        .code_editor()
                        .lock_focus(true)
                        .interactive(!read_only)
                        .frame(egui::Frame::NONE)
                        .margin(egui::Margin {
                            left: 6,
                            right: 6,
                            top: top_pad as i8,
                            bottom: top_pad as i8,
                        })
                        .desired_width(f32::INFINITY)
                        .min_size(vec2(0.0, height))
                        .layouter(&mut layouter)
                        .show(ui);
                    // Altura real das linhas, tirada do próprio texto (evita deslocamento da numeração).
                    let row_h = if output.galley.rows.len() > 1 {
                        output.galley.rect.height() / output.galley.rows.len() as f32
                    } else {
                        row_h
                    };
                    let top = output.galley_pos.y;
                    // Números de linha: fundo #191919, #3a3a3a, linha atual #c0c0c0 sobre #242424.
                    let mut shapes = vec![egui::Shape::rect_filled(g, 0.0, hex(0x191919))];
                    let line_rect = |n: usize| {
                        Rect::from_min_size(
                            pos2(g.min.x, top + (n - 1) as f32 * row_h),
                            vec2(gutter_w, row_h),
                        )
                    };
                    if let Some(l) = err_line.filter(|l| *l >= 1 && *l <= lines) {
                        shapes.push(egui::Shape::rect_filled(line_rect(l), 0.0, hex(0x3a0000)));
                    }
                    if let Some(l) = dbg_line.filter(|l| *l >= 1 && *l <= lines) {
                        shapes.push(egui::Shape::rect_filled(line_rect(l), 0.0, hex(0x3a3410)));
                    }
                    shapes.push(egui::Shape::rect_filled(
                        line_rect(cur_line.clamp(1, lines)),
                        0.0,
                        hex(0x242424),
                    ));
                    let clip = ui.clip_rect();
                    let first =
                        (((clip.min.y - top) / row_h).floor().max(0.0) as usize + 1).min(lines);
                    let last =
                        (((clip.max.y - top) / row_h).ceil().max(0.0) as usize + 1).min(lines);
                    ui.fonts_mut(|f| {
                        for n in first..=last {
                            let r = line_rect(n);
                            let c = if n == cur_line {
                                hex(0xc0c0c0)
                            } else {
                                hex(0x3a3a3a)
                            };
                            let gal = f.layout_no_wrap(n.to_string(), font.clone(), c);
                            let pos = pos2(r.max.x - 6.0 - gal.size().x, r.min.y);
                            shapes.push(egui::Shape::galley(pos, gal, c));
                        }
                    });
                    ui.painter().set(gutter_shape, egui::Shape::Vec(shapes));
                    let full_w = output.response.rect.width().max(ui.clip_rect().width());
                    let y = output.galley_pos.y + (cur_line.max(1) - 1) as f32 * row_h;
                    let r = Rect::from_min_size(
                        pos2(output.response.rect.min.x, y),
                        vec2(full_w, row_h),
                    );
                    ui.painter()
                        .set(band, egui::Shape::rect_filled(r, 0.0, hex(0x242424)));
                    if let Some(l) = err_line {
                        let y = output.galley_pos.y + (l.saturating_sub(1)) as f32 * row_h;
                        let r = Rect::from_min_size(
                            pos2(output.response.rect.min.x, y),
                            vec2(full_w, row_h),
                        );
                        ui.painter()
                            .set(err_band, egui::Shape::rect_filled(r, 0.0, hex(0x3a0000)));
                    }
                    // Linha onde o depurador parou: faixa amarela escura com seta no começo.
                    if let Some(l) = dbg_line.filter(|l| *l >= 1) {
                        let y = output.galley_pos.y + (l - 1) as f32 * row_h;
                        let r = Rect::from_min_size(
                            pos2(output.response.rect.min.x, y),
                            vec2(full_w, row_h),
                        );
                        ui.painter().set(
                            err_band,
                            egui::Shape::Vec(vec![
                                egui::Shape::rect_filled(r, 0.0, hex(0x2e2a10)),
                                egui::Shape::rect_filled(
                                    Rect::from_min_size(r.min, vec2(3.0, row_h)),
                                    0.0,
                                    hex(0xc9a227),
                                ),
                            ]),
                        );
                    }
                    if let Some(cr) = output.cursor_range {
                        let [a, b] = cr.sorted_cursors();
                        out_cursor = Some((a.index.0, b.index.0));
                        let pos = output.galley.pos_from_cursor(cr.primary);
                        galley_info = Some(output.galley_pos + pos.left_bottom().to_vec2());
                        if let Some((at, text)) = &ghost {
                            if *at == b.index.0 && a.index.0 == b.index.0 {
                                let tl = output.galley_pos + pos.left_top().to_vec2();
                                let left = output.galley_pos.x + output.galley.rect.min.x;
                                panels::paint_ghost(ui.painter(), tl, left, row_h, &font, text);
                            }
                        }
                    }
                });
            });
        d.hl = hl;
        if let Some((a, b)) = out_cursor {
            d.cursor = (a, b);
        }
        if let (Some(comp), Some(pos)) = (&self.completion, galley_info) {
            let mut clicked = None;
            egui::Area::new(egui::Id::unique("completion_popup"))
                .fixed_pos(pos)
                .order(egui::Order::Foreground)
                .show(&ctx, |ui| {
                    egui::Frame::popup(ui.style())
                        .fill(BG_MODAL)
                        .show(ui, |ui| {
                            ui.set_max_width(420.0);
                            for (i, (t, desc)) in comp.items.iter().enumerate().take(12) {
                                let r = ui.selectable_label(
                                    i == comp.sel,
                                    RichText::new(format!("{t}   {desc}"))
                                        .monospace()
                                        .size(12.0),
                                );
                                if r.clicked() {
                                    clicked = Some(i);
                                }
                            }
                        });
                });
            if let Some(i) = clicked {
                if let Some(c) = &mut self.completion {
                    c.sel = i;
                }
            }
        }
        if self.completion.is_some() && !ctx.memory(|m| m.has_focus(id)) {
            self.completion = None;
        }
    }

    // ───────────────────────────── Painel inferior (bottom_panel.py) ─────────────────────────────

    fn bottom_panel(&mut self, ui: &mut egui::Ui) {
        let full = ui.max_rect();
        ui.spacing_mut().item_spacing = Vec2::ZERO;
        // Alça de 5px com três pontos (vermelhos ao passar o mouse)
        let (h, _) = ui.allocate_exact_size(vec2(full.width(), 5.0), Sense::hover());
        let near = ui
            .ctx()
            .pointer_hover_pos()
            .is_some_and(|p| (p.y - full.min.y).abs() < 6.0 && full.x_range().contains(p.x));
        let p = ui.painter();
        p.hline(
            full.x_range(),
            full.min.y + 0.5,
            Stroke::new(1.0, BORDER_MID),
        );
        for dx in [-8.0, 0.0, 8.0] {
            p.circle_filled(
                pos2(h.center().x + dx, h.center().y + 0.5),
                2.0,
                if near { ACCENT } else { hex(0x333333) },
            );
        }
        // Abas
        let (tabs_r, _) = ui.allocate_exact_size(vec2(full.width(), 24.0), Sense::hover());
        ui.painter().rect_filled(tabs_r, 0.0, hex(0x111111));
        look::hline_at(ui.painter(), tabs_r, true, hex(0x1e1e1e));
        let show_cp = self.cardputer_visible();
        if !show_cp && self.bottom_tab == BottomTab::Cardputer {
            self.bottom_tab = BottomTab::Terminal;
        }
        let show_dev = self.device_visible();
        if !show_dev && self.bottom_tab == BottomTab::Device {
            self.bottom_tab = BottomTab::Terminal;
        }
        ui.scope_builder(
            UiBuilder::new()
                .max_rect(tabs_r)
                .layout(Layout::left_to_right(Align::Center)),
            |ui| {
                ui.spacing_mut().item_spacing.x = 0.0;
                for (t, label) in [
                    (BottomTab::Terminal, "Terminal"),
                    (BottomTab::Errors, "Erros"),
                    (BottomTab::Serial, "Saída Serial"),
                    (BottomTab::Plotter, "Plotter"),
                    (BottomTab::Shell, "Shell"),
                    (BottomTab::Debugger, "Debugger"),
                    (BottomTab::Device, "DISPOSITIVO"),
                    (BottomTab::Cardputer, "Cardputer"),
                    (BottomTab::Log, "Log"),
                ] {
                    if (t == BottomTab::Cardputer && !show_cp)
                        || (t == BottomTab::Device && !show_dev)
                    {
                        continue;
                    }
                    if look::underline_tab(
                        ui,
                        label,
                        self.bottom_tab == t,
                        24.0,
                        13.0,
                        11.0,
                        TEXT_BB,
                        TEXT_MUTED,
                        ACCENT,
                        1.5,
                    )
                    .clicked()
                    {
                        self.bottom_tab = t;
                    }
                }
            },
        );
        let rest = Rect::from_min_max(pos2(full.min.x, tabs_r.max.y), full.max);
        ui.scope_builder(
            UiBuilder::new()
                .max_rect(rest)
                .layout(Layout::top_down(Align::Min)),
            |ui| match self.bottom_tab {
                BottomTab::Terminal => self.terminal_view(ui, false),
                BottomTab::Errors => self.terminal_view(ui, true),
                BottomTab::Serial => self.serial_tab(ui),
                other => {
                    egui::Frame::new()
                        .inner_margin(egui::Margin::same(6))
                        .show(ui, |ui| {
                            ui.spacing_mut().item_spacing = vec2(6.0, 4.0);
                            match other {
                                BottomTab::Plotter => self.plotter_tab(ui),
                                BottomTab::Cardputer => self.cardputer_tab(ui),
                                BottomTab::Shell => self.shell_tab(ui),
                                BottomTab::Debugger => self.debugger_tab(ui),
                                BottomTab::Device => self.device_tab(ui),
                                _ => self.log_tab(ui),
                            }
                            // Ocupa o resto: assim o painel fica do tamanho escolhido, sem encolher sozinho.
                            let rest = ui.available_size();
                            if rest.y > 0.0 {
                                ui.allocate_space(rest);
                            }
                        });
                }
            },
        );
    }

    /// Terminal e Erros: fundo #0e0e0e, margem 7/13, monoespaçada 10pt, sem quebra.
    /// Nos erros, cada mensagem ganha um link "↳ arquivo : linha N" (como log_error).
    fn terminal_view(&mut self, ui: &mut egui::Ui, errors: bool) {
        let lines = std::mem::take(if errors {
            &mut self.errors
        } else {
            &mut self.terminal
        });
        let mut jump: Option<String> = None;
        let mut clear = false;
        let font = FontId::monospace(13.3);
        let row_h = ui.fonts_mut(|f| f.row_height(&font)) + 1.0;
        // Linhas a mostrar (nos erros, com a linha do link logo abaixo)
        let mut rows: Vec<(String, Color32, bool, usize)> = Vec::with_capacity(lines.len());
        for (i, l) in lines.iter().enumerate() {
            rows.push((l.text.clone(), kind_color(l.kind), false, i));
            if errors {
                if let Some((path, n)) = self.parse_error_location(&l.text) {
                    let name = path
                        .file_name()
                        .unwrap_or_default()
                        .to_string_lossy()
                        .to_string();
                    rows.push((format!("  ↳ {name} : linha {n}"), TERM_INFO, true, i));
                }
            }
        }
        let resp = egui::Frame::new()
            .inner_margin(egui::Margin::symmetric(13, 7))
            .show(ui, |ui| {
                egui::ScrollArea::both()
                    .id_salt(if errors { "errs" } else { "term" })
                    .auto_shrink([false, false])
                    .stick_to_bottom(true)
                    .show_rows(ui, row_h, rows.len(), |ui, range| {
                        for (text, color, link, i) in &rows[range] {
                            let mut rt = RichText::new(text).font(font.clone()).color(*color);
                            if *link {
                                rt = rt.underline();
                            }
                            let r = ui.add(egui::Label::new(rt).sense(Sense::click()).extend());
                            let r = if *link {
                                r.on_hover_cursor(egui::CursorIcon::PointingHand)
                            } else {
                                r
                            };
                            if (*link && r.clicked())
                                || r.double_clicked()
                                || (r.clicked() && lines[*i].to_errors)
                            {
                                jump = Some(lines[*i].text.clone());
                            }
                        }
                    });
            })
            .response;
        resp.context_menu(|ui| {
            look::menu_style(ui);
            if look::menu_item(ui, "Limpar", "").clicked() {
                clear = true;
                ui.close();
            }
        });
        let slot = if errors {
            &mut self.errors
        } else {
            &mut self.terminal
        };
        *slot = if clear { vec![] } else { lines };
        if let Some(t) = jump {
            self.jump_to_error(&t);
        }
    }

    /// Saída Serial (serial_monitor_widget.py).
    fn serial_tab(&mut self, ui: &mut egui::Ui) {
        let w = ui.available_width();
        let (top, _) = ui.allocate_exact_size(vec2(w, 30.0), Sense::hover());
        ui.painter().rect_filled(top, 0.0, hex(0x111111));
        look::hline_at(ui.painter(), top, true, hex(0x1e1e1e));
        ui.scope_builder(
            UiBuilder::new()
                .max_rect(top.shrink2(vec2(8.0, 0.0)))
                .layout(Layout::left_to_right(Align::Center)),
            |ui| {
                ui.spacing_mut().item_spacing.x = 6.0;
                ui.label(RichText::new("Porta:").size(11.0).color(TEXT_MUTED));
                let hint = self
                    .port
                    .clone()
                    .unwrap_or_else(|| "COM3 / /dev/ttyUSB0".into());
                ui.add(field(
                    &mut self.serial_port_text,
                    &hint,
                    110.0,
                    11.0,
                    TEXT_DD,
                    hex(0x111111),
                    3,
                ));
                ui.label(RichText::new("Baud:").size(11.0).color(TEXT_MUTED));
                egui::ComboBox::from_id_salt("baud")
                    .selected_text(RichText::new(self.settings.serial_baud.to_string()).size(11.0))
                    .width(80.0)
                    .show_ui(ui, |ui| {
                        for b in BAUDS {
                            ui.selectable_value(&mut self.settings.serial_baud, b, b.to_string());
                        }
                    });
                let font = FontId::proportional(11.0);
                if self.serial.is_some() {
                    if look::color_button(
                        ui,
                        "■ Desconectar",
                        font.clone(),
                        hex(0xe07070),
                        vec2(96.0, 22.0),
                        hex(0x3a1a1a),
                        hex(0x4a1e1e),
                        3.0,
                        Stroke::NONE,
                    )
                    .clicked()
                    {
                        self.serial = None;
                        self.serial_lines.push("[desconectado]".into());
                    }
                } else if look::color_button(
                    ui,
                    "● Conectar",
                    font.clone(),
                    TERM_OK,
                    vec2(86.0, 22.0),
                    hex(0x1a3a1a),
                    hex(0x1e4a1e),
                    3.0,
                    Stroke::NONE,
                )
                .clicked()
                {
                    let port = Some(self.serial_port_text.trim().to_string())
                        .filter(|s| !s.is_empty())
                        .or_else(|| self.port.clone());
                    match port {
                        Some(p) => match SerialConn::open(&p, self.settings.serial_baud) {
                            Ok(s) => {
                                self.serial_lines.push(format!(
                                    "[conectado a {p} @ {}]",
                                    self.settings.serial_baud
                                ));
                                self.serial = Some(s);
                            }
                            Err(e) => self.serial_lines.push(format!("[erro] {e}")),
                        },
                        None => self.serial_lines.push("[digite a porta, ex.: COM3]".into()),
                    }
                }
                let hov = ui
                    .rect_contains_pointer(Rect::from_min_size(ui.cursor().min, vec2(56.0, 22.0)));
                if look::color_button(
                    ui,
                    "Limpar",
                    font,
                    if hov { TEXT_BB } else { TEXT_DIM },
                    vec2(56.0, 22.0),
                    hex(0x222222),
                    hex(0x333333),
                    3.0,
                    Stroke::NONE,
                )
                .clicked()
                {
                    self.serial_lines.clear();
                }
            },
        );
        let out_h = (ui.available_height() - 30.0).max(20.0);
        let (out_r, _) = ui.allocate_exact_size(vec2(w, out_h), Sense::hover());
        ui.scope_builder(
            UiBuilder::new().max_rect(out_r.shrink2(vec2(13.0, 7.0))),
            |ui| {
                egui::ScrollArea::both()
                    .id_salt("serial_scroll")
                    .auto_shrink([false, false])
                    .stick_to_bottom(true)
                    .show_rows(ui, 18.0, self.serial_lines.len(), |ui, range| {
                        for l in &self.serial_lines[range] {
                            ui.label(
                                RichText::new(l)
                                    .font(FontId::monospace(13.3))
                                    .color(TEXT_MAIN),
                            );
                        }
                    });
            },
        );
        let (bot, _) = ui.allocate_exact_size(vec2(w, 30.0), Sense::hover());
        ui.painter().rect_filled(bot, 0.0, hex(0x111111));
        look::hline_at(ui.painter(), bot, false, hex(0x1e1e1e));
        ui.scope_builder(
            UiBuilder::new()
                .max_rect(bot.shrink2(vec2(8.0, 3.0)))
                .layout(Layout::right_to_left(Align::Center)),
            |ui| {
                ui.spacing_mut().item_spacing.x = 6.0;
                let send = look::color_button(
                    ui,
                    "Enviar",
                    FontId::proportional(11.0),
                    TERM_INFO,
                    vec2(60.0, 22.0),
                    hex(0x1a2a3a),
                    hex(0x1e3a4a),
                    3.0,
                    Stroke::NONE,
                )
                .clicked();
                let r = ui.add(field(
                    &mut self.serial_input,
                    "Enviar mensagem para a placa...",
                    ui.available_width(),
                    11.0,
                    TEXT_DD,
                    hex(0x111111),
                    3,
                ));
                let enter = r.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter));
                if (send || enter) && !self.serial_input.is_empty() {
                    if let Some(s) = &self.serial {
                        let mut data = self.serial_input.clone().into_bytes();
                        data.extend_from_slice(self.serial_ending.bytes());
                        s.send(&data);
                        self.serial_lines.push(format!("» {}", self.serial_input));
                        self.serial_input.clear();
                    } else {
                        self.serial_lines.push("[não conectado]".into());
                    }
                    r.request_focus();
                }
            },
        );
    }

    // ───────────────────────────── Assistente local (ai_panel.py) ─────────────────────────────

    fn ai_send(&mut self) {
        let q = self.ai_input.trim().to_string();
        if q.is_empty() || self.ai_rx.is_some() {
            return;
        }
        self.ai_input.clear();
        self.ai_history.push(ai::Msg {
            role: "user".into(),
            content: q,
        });
        if self.ai_history.len() > 12 {
            let n = self.ai_history.len() - 12;
            self.ai_history.drain(..n);
        }
        self.ai_blocks.clear();
        let history: Vec<ai::Msg> = self
            .ai_history
            .iter()
            .filter(|m| m.role != "erro")
            .cloned()
            .collect();
        let mut ctxt = String::new();
        if self.ai_with_file {
            if let Some(d) = self.active_doc() {
                ctxt = d.text.chars().take(12000).collect();
                let (a, b) = (d.cursor.0.min(d.cursor.1), d.cursor.0.max(d.cursor.1));
                if a != b {
                    let sel: String = d.text.chars().skip(a).take(b - a).collect();
                    ctxt.push_str(&format!("\n```\nTrecho selecionado:\n```\n{sel}"));
                }
            }
        }
        let (tx, rx) = unbounded();
        ai::chat(
            self.settings.ollama_url.clone(),
            self.settings.ollama_model.clone(),
            history,
            ctxt,
            tx,
        );
        self.ai_rx = Some(rx);
        self.ai_status = "Gerando… O primeiro uso pode carregar o modelo.".into();
    }

    fn ai_insert(&mut self, code: String) {
        let Some(d) = self.docs.get_mut(self.active) else {
            self.ai_status =
                "Crie ou abra um arquivo para inserir; o código também pode ser copiado.".into();
            return;
        };
        let (a, b) = (d.cursor.0.min(d.cursor.1), d.cursor.0.max(d.cursor.1));
        let (ba, bb) = (edit::byte_of(&d.text, a), edit::byte_of(&d.text, b));
        d.text.replace_range(ba..bb, &code);
        let end = a + code.chars().count();
        d.set_sel = Some((end, end));
        self.ai_status = "Código inserido · Ctrl+Z desfaz · Ctrl+R verifica".into();
    }

    fn ai_panel(&mut self, ui: &mut egui::Ui) {
        let full = ui.max_rect();
        ui.spacing_mut().item_spacing = Vec2::ZERO;
        // Cabeçalho
        let (hdr, _) = ui.allocate_exact_size(vec2(full.width(), 36.0), Sense::hover());
        ui.painter().rect_filled(hdr, 0.0, BG_SIDEBAR_HDR);
        look::hline_at(ui.painter(), hdr, true, BORDER_MID);
        ui.scope_builder(
            UiBuilder::new()
                .max_rect(Rect::from_min_max(
                    hdr.min + vec2(10.0, 0.0),
                    hdr.max - vec2(6.0, 0.0),
                ))
                .layout(Layout::left_to_right(Align::Center)),
            |ui| {
                ui.spacing_mut().item_spacing.x = 6.0;
                ui.add(look::icon(Icon::AiChat, 18.0));
                ui.label(RichText::new("ASSISTENTE").size(11.0).color(TEXT_DD));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.spacing_mut().item_spacing.x = 2.0;
                    if look::small_icon_button(ui, Icon::Close, "Fechar chat (Ctrl+Alt+A)")
                        .clicked()
                    {
                        self.ai_open = false;
                    }
                    if look::small_icon_button(ui, Icon::Refresh, "Verificar conexão com Ollama")
                        .clicked()
                    {
                        let (tx, rx) = unbounded();
                        ai::list_models(self.settings.ollama_url.clone(), tx);
                        self.ai_models_rx = Some(rx);
                        self.ai_status = "Verificando Ollama…".into();
                    }
                    if ui
                        .add_enabled_ui(self.ai_rx.is_none(), |ui| {
                            look::small_icon_button(ui, Icon::Add, "Nova conversa")
                        })
                        .inner
                        .clicked()
                    {
                        self.ai_history.clear();
                        self.ai_blocks.clear();
                        self.ai_status = "Nova conversa · contexto da placa ativa".into();
                    }
                });
            },
        );
        let body = Rect::from_min_max(
            pos2(full.min.x + 10.0, hdr.max.y + 10.0),
            full.max - vec2(10.0, 10.0),
        );
        ui.scope_builder(UiBuilder::new().max_rect(body).layout(Layout::top_down(Align::Min)), |ui| {
            ui.spacing_mut().item_spacing = vec2(6.0, 8.0);
            let w = ui.available_width();
            ui.horizontal(|ui| {
                ui.label(RichText::new(&self.settings.ollama_model).size(11.0).color(TEXT_BB));
                egui::Frame::new().fill(hex(0x202020)).stroke(Stroke::new(1.0, hex(0x333333))).corner_radius(3).inner_margin(egui::Margin::symmetric(4, 1)).show(ui, |ui| {
                    ui.label(RichText::new("LOCAL").size(9.0).color(TEXT_99));
                });
            });
            if ui.checkbox(&mut self.settings.ai_inline, RichText::new("Sugerir código enquanto digito (Tab aceita)").size(11.0).color(TEXT_BB)).changed() {
                self.settings.save();
                self.ghost = None;
            }
            // Contexto: placa · linguagem / arquivo
            let lang = match self.active_doc().map(|d| d.syntax) {
                Some(Syntax::Python) => "Python",
                Some(Syntax::Verilog) => "Verilog",
                Some(_) => "C",
                None => {
                    if self.board().default_lang == Lang::Python {
                        "Python"
                    } else {
                        "C"
                    }
                }
            };
            let file = self.active_doc().map(|d| d.title()).unwrap_or_else(|| "Nenhum arquivo aberto".into());
            let ctx_text = format!("{} · {}\n{}", self.settings.board_id, lang, file);
            let r = egui::Frame::new().fill(hex(0x141414)).inner_margin(egui::Margin { left: 10, right: 8, top: 6, bottom: 6 }).show(ui, |ui| {
                ui.set_width(w - 18.0);
                ui.label(RichText::new(ctx_text).size(11.0).color(TEXT_99));
            });
            ui.painter().rect_filled(Rect::from_min_size(r.response.rect.min, vec2(2.0, r.response.rect.height())), 0.0, ACCENT);

            let blocks_h = if self.ai_blocks.is_empty() { 0.0 } else { 24.0 + 8.0 + 26.0 + 8.0 };
            let bottom_h = blocks_h + 88.0 + 8.0 + 14.0 + 8.0 + 26.0;
            let view_h = (ui.available_height() - bottom_h).max(60.0);
            egui::Frame::new().fill(hex(0x1e1e1e)).stroke(Stroke::new(1.0, BORDER)).inner_margin(egui::Margin::same(8)).show(ui, |ui| {
                egui::ScrollArea::vertical().id_salt("ai_view").auto_shrink([false, false]).max_height(view_h - 18.0).min_scrolled_height(view_h - 18.0).stick_to_bottom(true).show(ui, |ui| {
                    ui.spacing_mut().item_spacing.y = 4.0;
                    ui.set_width(ui.available_width());
                    if self.ai_history.is_empty() && self.ai_rx.is_none() {
                        ui.label(RichText::new("Código para a sua placa").font(look::bold(15.0)).color(TEXT_DD));
                        ui.label(RichText::new("Gere, explique ou revise código com as bibliotecas da Alpha IDE.").size(12.0).color(TEXT_MAIN));
                        ui.label(RichText::new("Selecione um trecho no editor e descreva o que precisa. O arquivo ativo e as APIs da placa acompanham a conversa.").size(12.0).color(TEXT_99));
                        ui.label(RichText::new("Executado no Ollama deste computador.").size(12.0).color(hex(0x8fb897)));
                    }
                    let mut msgs: Vec<(String, String)> = self
                        .ai_history
                        .iter()
                        .map(|m| {
                            let who = match m.role.as_str() {
                                "user" => "Você",
                                "assistant" => "Qwen",
                                _ => "Erro",
                            };
                            (who.to_string(), m.content.clone())
                        })
                        .collect();
                    if self.ai_rx.is_some() {
                        msgs.push(("Qwen".into(), "…".into()));
                    }
                    for (who, text) in msgs {
                        ui.add_space(4.0);
                        ui.label(RichText::new(who).font(look::bold(12.0)).color(hex(0x8fb897)));
                        message_ui(ui, &text);
                    }
                });
            });
            if !self.ai_blocks.is_empty() {
                let sel = self.ai_block_sel.min(self.ai_blocks.len() - 1);
                let label = |i: usize, code: &str| {
                    let first = code.trim().lines().next().unwrap_or("(vazio)");
                    format!("Bloco {} · {}", i + 1, first.chars().take(45).collect::<String>())
                };
                egui::ComboBox::from_id_salt("ai_blocks")
                    .selected_text(RichText::new(label(sel, &self.ai_blocks[sel])).size(12.0))
                    .width(w - 8.0)
                    .show_ui(ui, |ui| {
                        for (i, b) in self.ai_blocks.iter().enumerate() {
                            ui.selectable_value(&mut self.ai_block_sel, i, label(i, b));
                        }
                    })
                    .response
                    .on_hover_text("Blocos de código da última resposta completa");
                let mut insert = None;
                ui.columns(2, |c| {
                    if c[0].add_sized(vec2(c[0].available_width(), 26.0), egui::Button::new(RichText::new("Copiar código").size(12.0))).clicked() {
                        c[0].ctx().copy_text(self.ai_blocks[sel].clone());
                        self.ai_status = "Código copiado".into();
                    }
                    if c[1].add_sized(vec2(c[1].available_width(), 26.0), egui::Button::new(RichText::new("Inserir no cursor").size(12.0))).clicked() {
                        insert = Some(self.ai_blocks[sel].clone());
                    }
                });
                if let Some(code) = insert {
                    self.ai_insert(code);
                }
            }
            // Entrada: Enter envia, Shift+Enter quebra linha
            let input_id = egui::Id::unique("ai_input");
            let focused = ui.ctx().memory(|m| m.has_focus(input_id));
            let enter = focused && ui.input_mut(|i| i.consume_key(Modifiers::NONE, Key::Enter));
            let focus_border = if focused { hex(0x8b3434) } else { MENU_BORDER_C };
            egui::Frame::new().fill(hex(0x1e1e1e)).stroke(Stroke::new(1.0, focus_border)).corner_radius(4).show(ui, |ui| {
                egui::ScrollArea::vertical().id_salt("ai_input_scroll").max_height(86.0).min_scrolled_height(86.0).show(ui, |ui| {
                    ui.add(
                        TextEdit::multiline(&mut self.ai_input)
                            .id(input_id)
                            .hint_text(RichText::new("Peça código ou explique uma seleção…").color(TEXT_MUTED))
                            .font(FontId::proportional(12.0))
                            .text_color(TEXT_DD)
                            .frame(egui::Frame::NONE)
                            .margin(egui::Margin::same(6))
                            .desired_width(w - 2.0)
                            .desired_rows(4),
                    );
                });
            });
            if enter {
                self.ai_send();
            }
            ui.label(RichText::new("Enter envia · Shift+Enter quebra linha · Ctrl+Espaço completa APIs").size(10.0).color(TEXT_DIM));
            ui.horizontal(|ui| {
                let st = look::elide(ui, &self.ai_status, &FontId::proportional(11.0), w - 80.0);
                ui.label(RichText::new(st).size(11.0).color(TEXT_DIM)).on_hover_text(self.ai_status.clone());
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if self.ai_rx.is_some() {
                        if ui.add(egui::Button::new(RichText::new("Parar").size(12.0))).clicked() {
                            self.ai_rx = None;
                            self.ai_status = "Geração interrompida".into();
                        }
                    } else if look::color_button(ui, "Enviar", FontId::proportional(12.0), hex(0xeeeeee), vec2(64.0, 26.0), ACCENT, hex(0x802020), 4.0, Stroke::new(1.0, hex(0x803030))).clicked() {
                        self.ai_send();
                    }
                });
            });
        });
    }

    // ───────────────────────────── Diálogos pequenos ─────────────────────────────

    fn small_dialogs(&mut self, ctx: &egui::Context) {
        if self.new_file_open {
            let mut create = false;
            let mut close = false;
            egui::Modal::new(egui::Id::unique("new_file_modal")).show(ctx, |ui| {
                ui.set_width(300.0);
                ui.label(
                    RichText::new("Novo arquivo")
                        .font(look::bold(13.0))
                        .color(TEXT_DD),
                );
                ui.add_space(8.0);
                ui.label(RichText::new("Nome do arquivo").size(11.0).color(TEXT_DIM));
                let r = ui.add(
                    TextEdit::singleline(&mut self.new_file_name)
                        .hint_text("ex: sensor.py")
                        .desired_width(f32::INFINITY),
                );
                r.request_focus();
                if r.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter)) {
                    create = true;
                }
                ui.add_space(10.0);
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if look::color_button(
                        ui,
                        "Criar",
                        FontId::proportional(12.0),
                        Color32::WHITE,
                        vec2(70.0, 26.0),
                        ACCENT,
                        hex(0x8a1a1a),
                        4.0,
                        Stroke::NONE,
                    )
                    .clicked()
                    {
                        create = true;
                    }
                    if ui.button("Cancelar").clicked() || ui.input(|i| i.key_pressed(Key::Escape)) {
                        close = true;
                    }
                });
            });
            if create {
                self.create_project_file();
                close = true;
            }
            if close {
                self.new_file_open = false;
            }
        }
        if self.git_open {
            self.git_window(ctx);
        }
        if self.esim.open {
            self.eletrosim_window(ctx);
        }
        if let Some(Confirm::DeleteProject(path)) = &self.confirm {
            let path = path.clone();
            let mut answer = None;
            egui::Modal::new(egui::Id::unique("delete_project")).show(ctx, |ui| {
                ui.set_width(360.0);
                ui.label(
                    RichText::new("Excluir pasta inteira?")
                        .font(look::bold(13.0))
                        .color(TEXT_DD),
                );
                ui.add_space(6.0);
                ui.label(
                    RichText::new(path.display().to_string())
                        .size(11.0)
                        .color(TEXT_DIM),
                );
                ui.label(
                    RichText::new("A pasta e todos os arquivos dela serão apagados.").size(12.0),
                );
                ui.add_space(10.0);
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if look::color_button(
                        ui,
                        "Excluir",
                        FontId::proportional(12.0),
                        Color32::WHITE,
                        vec2(80.0, 26.0),
                        ACCENT,
                        hex(0x8a1a1a),
                        4.0,
                        Stroke::NONE,
                    )
                    .clicked()
                    {
                        answer = Some(true);
                    }
                    if ui.button("Cancelar").clicked() {
                        answer = Some(false);
                    }
                });
            });
            if let Some(yes) = answer {
                self.confirm = None;
                if yes {
                    match std::fs::remove_dir_all(&path) {
                        Ok(_) => {
                            self.log(format!("Pasta excluída: {}", path.display()), Kind::Muted)
                        }
                        Err(e) => self.log(
                            format!("Não consegui excluir {}: {e}", path.display()),
                            Kind::Err,
                        ),
                    }
                    if self.sketch_sel.as_ref() == Some(&path) {
                        self.sketch_sel = None;
                    }
                    self.sketch_cache = None;
                }
            }
        }
    }

    /// Arquivo ▸ Novo arquivo no projeto (como _cmd_new_file: .py se não houver extensão).
    fn create_project_file(&mut self) {
        let mut name = self.new_file_name.trim().to_string();
        if name.is_empty() {
            return;
        }
        if !name.contains('.') {
            name.push_str(".py");
        }
        let dir = self.project_dir_or_root();
        let path = dir.join(&name);
        if path.exists() {
            self.log(format!("Arquivo '{name}' já existe."), Kind::Warn);
            return;
        }
        let lang = if name.ends_with(".py") {
            Some(Lang::Python)
        } else if name.ends_with(".ino") {
            Some(Lang::Ino)
        } else if name.ends_with(".c") || name.ends_with(".h") {
            Some(Lang::C)
        } else {
            None
        };
        let stub = match lang {
            Some(l) => project::stub(&self.settings.board_id, l, &name),
            None => format!("# {name}\n"),
        };
        match std::fs::write(&path, stub) {
            Ok(_) => {
                self.open_path(&path);
                self.sketch_cache = None;
            }
            Err(e) => self.log(
                format!("Não consegui criar {}: {e}", path.display()),
                Kind::Err,
            ),
        }
    }
}

const MENU_BORDER_C: Color32 = look::MENU_BORDER;

/// Campo de uma linha no estilo QLineEdit da versão PyQt6.
fn field<'a>(
    text: &'a mut String,
    hint: &str,
    w: f32,
    size: f32,
    color: Color32,
    bg: Color32,
    pad_y: i8,
) -> TextEdit<'a> {
    TextEdit::singleline(text)
        .hint_text(RichText::new(hint).color(TEXT_MUTED))
        .font(FontId::proportional(size))
        .text_color(color)
        .background_color(bg)
        .margin(egui::Margin::symmetric(6, pad_y))
        .desired_width(w)
}

/// Mensagem do assistente: texto normal e blocos ``` em fundo #111 (message_html).
fn message_ui(ui: &mut egui::Ui, text: &str) {
    let mut rest = text;
    loop {
        let Some(a) = rest.find("```") else {
            if !rest.trim().is_empty() {
                ui.label(
                    RichText::new(rest.trim_matches('\n'))
                        .size(12.0)
                        .color(TEXT_MAIN),
                );
            }
            break;
        };
        let before = &rest[..a];
        if !before.trim().is_empty() {
            ui.label(
                RichText::new(before.trim_matches('\n'))
                    .size(12.0)
                    .color(TEXT_MAIN),
            );
        }
        let after = &rest[a + 3..];
        let body_start = after.find('\n').map(|i| i + 1).unwrap_or(after.len());
        let body = &after[body_start..];
        let (code, next) = match body.find("```") {
            Some(e) => (&body[..e], &body[e + 3..]),
            None => (body, ""),
        };
        egui::Frame::new()
            .fill(hex(0x111111))
            .inner_margin(egui::Margin::same(10))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.label(
                    RichText::new(code.trim_end_matches('\n'))
                        .font(FontId::monospace(12.0))
                        .color(hex(0xb8d6c2)),
                );
            });
        rest = next;
        if rest.is_empty() {
            break;
        }
    }
}
