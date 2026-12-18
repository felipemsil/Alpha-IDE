//! Gerenciador de Placas e Gerenciador de Bibliotecas (ui/board_manager.py e ui/library_manager.py).
use super::*;
use crate::look::hex;
use alpha_ide::core::boardmgr::{self, How, PACKAGES};
use alpha_ide::core::libraries::ArduinoLib;
use eframe::egui::{Stroke, vec2};

pub(super) struct BoardMgrUi {
    pub open: bool,
    /// Saída de `arduino-cli core list` (para saber quais núcleos estão instalados).
    cores: String,
    cores_rx: Option<Receiver<String>>,
    dl_rx: Option<Receiver<boardmgr::Progress>>,
    pub status: String,
    help: Option<&'static str>,
}

impl Default for BoardMgrUi {
    fn default() -> Self {
        BoardMgrUi {
            open: false,
            cores: String::new(),
            cores_rx: None,
            dl_rx: None,
            status: String::new(),
            help: None,
        }
    }
}

#[derive(Default)]
pub(super) struct LibsUi {
    results: Vec<ArduinoLib>,
    installed: Vec<ArduinoLib>,
    rx: Option<Receiver<(bool, Result<String, String>)>>,
    status: String,
    loaded: bool,
}

fn row_frame() -> egui::Frame {
    egui::Frame::new()
        .fill(hex(0x181818))
        .stroke(Stroke::new(1.0, hex(0x262626)))
        .corner_radius(6.0)
        .inner_margin(egui::Margin::symmetric(10, 8))
}

impl AlphaApp {
    pub(super) fn open_board_manager(&mut self) {
        self.bm.open = true;
        self.refresh_cores();
    }

    fn refresh_cores(&mut self) {
        let Some(cli) = boardmgr::arduino_cli(&self.settings.arduino_cli_path) else {
            return;
        };
        let (tx, rx) = unbounded();
        self.bm.cores_rx = Some(rx);
        std::thread::spawn(move || {
            let out = libraries::run_cli(&cli, &["core", "list"]).unwrap_or_default();
            let _ = tx.send(out);
        });
    }

    pub(super) fn managers_pump(&mut self) {
        if let Some(rx) = &self.bm.cores_rx {
            if let Ok(s) = rx.try_recv() {
                self.bm.cores = s;
                self.bm.cores_rx = None;
            }
        }
        let mut done = None;
        let msgs: Vec<boardmgr::Progress> = self
            .bm
            .dl_rx
            .as_ref()
            .map(|rx| rx.try_iter().collect())
            .unwrap_or_default();
        for p in msgs {
            match p {
                boardmgr::Progress::Line(l) => {
                    self.bm.status = l.clone();
                    self.log(l, Kind::Info);
                }
                boardmgr::Progress::Done(r) => done = Some(r),
            }
        }
        if let Some(r) = done {
            self.bm.dl_rx = None;
            match r {
                Ok(p) => {
                    self.settings.arduino_cli_path = p.display().to_string();
                    self.settings.save();
                    self.bm.status = "Arduino CLI instalado.".into();
                    self.log(
                        format!("Arduino CLI instalado em {}", p.display()),
                        Kind::Ok,
                    );
                    self.refresh_cores();
                }
                Err(e) => {
                    self.bm.status = e.clone();
                    self.log(e, Kind::Err);
                }
            }
        }
        if let Some(rx) = &self.libs.rx {
            if let Ok((installed, r)) = rx.try_recv() {
                self.libs.rx = None;
                match r {
                    Ok(json) => {
                        if installed {
                            self.libs.installed = libraries::parse_lib_list(&json);
                            self.libs.status = format!("{} instaladas", self.libs.installed.len());
                        } else {
                            self.libs.results = libraries::parse_lib_search(&json);
                            self.libs.status = format!("{} resultados", self.libs.results.len());
                        }
                    }
                    Err(e) => self.libs.status = e,
                }
            }
        }
    }

    pub(super) fn board_manager_window(&mut self, ctx: &egui::Context) {
        if !self.bm.open {
            return;
        }
        let mut open = true;
        let mut install: Option<&'static boardmgr::Package> = None;
        let mut download = false;
        let cli_saved = self.settings.arduino_cli_path.clone();
        let busy = self.running.is_some() || self.bm.dl_rx.is_some();
        egui::Window::new("Gerenciador de Placas").open(&mut open).default_width(600.0).default_height(520.0).show(ctx, |ui| {
            ui.label(RichText::new("O que cada placa precisa para compilar e gravar. As instalações rodam neste computador e aparecem no Terminal.").size(11.5).color(TEXT_DIM));
            ui.add_space(6.0);
            egui::ScrollArea::vertical().max_height(420.0).show(ui, |ui| {
                for p in PACKAGES {
                    let ok = boardmgr::installed(p, &cli_saved, &self.bm.cores);
                    row_frame().show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        ui.horizontal(|ui| {
                            let text_w = (ui.available_width() - 210.0).max(160.0);
                            ui.vertical(|ui| {
                                ui.set_width(text_w);
                                ui.label(RichText::new(p.name).size(13.0).strong().color(TEXT_WHITE));
                                ui.add(egui::Label::new(RichText::new(p.desc).size(11.0).color(TEXT_DIM)).wrap());
                            });
                            ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                                if ok {
                                    ui.label(RichText::new("✓ Instalado").size(11.5).color(TERM_OK));
                                } else {
                                    let label = match p.how {
                                        How::Manual(_) => "Como instalar",
                                        _ => "Instalar",
                                    };
                                    if ui.add_enabled(!busy, egui::Button::new(RichText::new(label).size(12.0)).min_size(vec2(96.0, 26.0))).clicked() {
                                        match p.how {
                                            How::ArduinoCli => download = true,
                                            How::Manual(t) => self.bm.help = Some(t),
                                            _ => install = Some(p),
                                        }
                                    }
                                    ui.label(RichText::new("Não instalado").size(11.5).color(TEXT_MUTED));
                                }
                            });
                        });
                    });
                    ui.add_space(4.0);
                }
            });
            if let Some(t) = self.bm.help {
                ui.separator();
                ui.label(RichText::new(t).size(11.5).color(TEXT_MAIN));
            }
            if !self.bm.status.is_empty() || busy {
                ui.separator();
                ui.horizontal(|ui| {
                    if busy {
                        ui.spinner();
                    }
                    ui.label(RichText::new(&self.bm.status).size(11.0).color(TEXT_DIM));
                });
            }
        });
        if !open {
            self.bm.open = false;
        }
        if download {
            let (tx, rx) = unbounded();
            self.bm.dl_rx = Some(rx);
            self.bm.status = "Baixando o Arduino CLI…".into();
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Terminal;
            boardmgr::download_arduino_cli(tx);
        }
        if let Some(p) = install {
            match boardmgr::install_steps(p, &cli_saved) {
                Ok(steps) => {
                    self.show_bottom = true;
                    self.bottom_tab = BottomTab::Terminal;
                    self.bm.status = format!("Instalando {}…", p.name);
                    self.log(format!("Instalando {}", p.name), Kind::Info);
                    self.start_steps(steps, "placas".into(), format!("{} instalado.", p.name));
                    self.after_done = Some(Box::new(|app: &mut AlphaApp, _ok: bool| {
                        app.bm.status.clear();
                        app.refresh_cores();
                    }));
                }
                Err(e) => self.bm.status = e,
            }
        }
    }

    // ───────────── Bibliotecas ─────────────

    /// Bibliotecas Arduino instaladas (para o menu "Bibliotecas"); a primeira chamada pede a lista.
    pub(super) fn arduino_installed_libs(&mut self) -> Vec<ArduinoLib> {
        if !self.libs.loaded
            && self.libs.rx.is_none()
            && boardmgr::arduino_cli(&self.settings.arduino_cli_path).is_some()
        {
            self.libs.loaded = true;
            self.libs_query(true);
        }
        self.libs.installed.clone()
    }

    fn libs_query(&mut self, installed: bool) {
        let Some(cli) = boardmgr::arduino_cli(&self.settings.arduino_cli_path) else {
            return;
        };
        let q = self.libs_search.trim().to_string();
        let (tx, rx) = unbounded();
        self.libs.rx = Some(rx);
        self.libs.status = if installed {
            "Lendo as instaladas…".into()
        } else {
            format!("Procurando \"{q}\"…")
        };
        std::thread::spawn(move || {
            let r = if installed {
                libraries::run_cli(&cli, &["lib", "list", "--format", "json"])
            } else {
                libraries::run_cli(&cli, &["lib", "search", &q, "--format", "json"])
            };
            let _ = tx.send((installed, r));
        });
    }

    /// Instalar manualmente (.zip / pasta): cada plataforma tem a sua pasta.
    pub(super) fn install_library_manual(&mut self, folder: bool) {
        let python = self
            .active_doc()
            .map(|d| d.syntax == Syntax::Python)
            .unwrap_or(self.board().default_lang == Lang::Python);
        let Some(pl) = libraries::platform_for(&self.settings.board_id, python) else {
            self.log("Esta placa/linguagem não tem bibliotecas.", Kind::Warn);
            return;
        };
        let dlg = rfd::FileDialog::new().set_title("Instalar biblioteca");
        let src = if folder {
            dlg.pick_folder()
        } else {
            match pl {
                Platform::MicroPython => dlg
                    .add_filter("Biblioteca", &["zip", "py", "mpy"])
                    .pick_file(),
                _ => dlg.add_filter("Biblioteca .zip", &["zip"]).pick_file(),
            }
        };
        let Some(src) = src else { return };
        let dest = match pl {
            Platform::Pic18Xc8 => libraries::pic18_root(),
            Platform::Arduino => libraries::arduino_user_libs(),
            Platform::MicroPython => libraries::micropython_root(),
        };
        match libraries::install_from(&src, &dest) {
            Ok(p) => {
                self.log(format!("Biblioteca instalada em {}", p.display()), Kind::Ok);
                if pl == Platform::MicroPython {
                    self.log(
                        "Para usar na placa, abra Bibliotecas e clique em Enviar à placa.",
                        Kind::Info,
                    );
                }
                self.libs.loaded = false;
            }
            Err(e) => self.log(e, Kind::Err),
        }
    }

    /// Envia uma biblioteca MicroPython da IDE para /lib da placa.
    fn send_mp_lib(&mut self, lib: &Path) {
        let Some(mp) = tools::pip_tool("mpremote") else {
            self.log(
                "mpremote não instalado: abra Ferramentas ▸ Gerenciador de Placas.",
                Kind::Err,
            );
            return;
        };
        let Some(port) = self.port.clone().or_else(|| {
            self.det
                .ports
                .iter()
                .find(|p| p.board_id.is_some())
                .map(|p| p.name.clone())
        }) else {
            self.log("Conecte a placa para enviar a biblioteca.", Kind::Warn);
            return;
        };
        if self.serial.as_ref().is_some_and(|s| s.port == port) {
            self.serial = None;
        }
        let mut args: Vec<String> = vec![
            "connect".into(),
            port,
            "exec".into(),
            "import os\ntry:\n os.mkdir('/lib')\nexcept OSError:\n pass".into(),
            "+".into(),
            "fs".into(),
            "cp".into(),
        ];
        if lib.is_dir() {
            args.push("-r".into());
        }
        args.push(lib.display().to_string());
        args.push(":/lib/".into());
        self.show_bottom = true;
        self.bottom_tab = BottomTab::Terminal;
        let name = libraries::module_name(lib);
        self.start_steps(
            vec![Step::new(mp.display().to_string(), args).timeout(180)],
            "bibliotecas".into(),
            format!("{name} enviada para /lib da placa."),
        );
    }

    pub(super) fn libraries_window(&mut self, ctx: &egui::Context) {
        let mut open = true;
        let python = self
            .active_doc()
            .map(|d| d.syntax == Syntax::Python)
            .unwrap_or(self.board().default_lang == Lang::Python);
        let platform = libraries::platform_for(&self.settings.board_id, python);
        let mut insert: Option<String> = None;
        let mut run: Option<(Vec<Step>, String)> = None;
        let mut manual: Option<bool> = None;
        let mut query: Option<bool> = None;
        let mut send_mp: Option<PathBuf> = None;
        let mut open_boards = false;
        let cli = boardmgr::arduino_cli(&self.settings.arduino_cli_path);
        if platform == Some(Platform::Arduino)
            && cli.is_some()
            && !self.libs.loaded
            && self.libs.rx.is_none()
        {
            self.libs.loaded = true;
            query = Some(true);
        }
        egui::Window::new("Gerenciador de Bibliotecas").open(&mut open).default_width(620.0).default_height(520.0).show(ctx, |ui| {
            let Some(pl) = platform else {
                ui.label("Esta placa/linguagem não tem bibliotecas. Escolha PIC18, ESP32, Pico ou Arduino UNO R4 na barra de baixo.");
                return;
            };
            ui.horizontal(|ui| {
                ui.label(RichText::new(pl.title()).color(TEXT_WHITE).strong());
                ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                    if ui.button("Instalar pasta…").clicked() {
                        manual = Some(true);
                    }
                    if ui.button(if pl == Platform::MicroPython { "Instalar .zip / .py…" } else { "Instalar .zip…" }).clicked() {
                        manual = Some(false);
                    }
                });
            });
            ui.separator();
            match pl {
                Platform::Pic18Xc8 => {
                    let libs = libraries::pic18_list();
                    if libs.is_empty() {
                        ui.label(format!("Nenhuma biblioteca em {}", libraries::pic18_root().display()));
                    }
                    egui::ScrollArea::vertical().max_height(400.0).show(ui, |ui| {
                        for l in libs {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new(&l.name).strong().color(TEXT_WHITE));
                                ui.label(RichText::new(&l.version).color(TEXT_DIM).small());
                                ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                                    if !l.include.is_empty() && ui.button("Adicionar ao código").clicked() {
                                        insert = Some(l.include.clone());
                                    }
                                });
                            });
                            if !l.description.is_empty() {
                                ui.label(RichText::new(&l.description).color(TEXT_DIM));
                            }
                            ui.separator();
                        }
                    });
                    ui.label(RichText::new("O Ctrl+R encontra sozinho os .c das bibliotecas usadas com #include \"x.h\".").color(TEXT_DIM).small());
                }
                Platform::Arduino => {
                    let Some(cli) = &cli else {
                        ui.label(RichText::new("O Arduino CLI ainda não está instalado.").color(TERM_ERR));
                        if ui.button("Abrir o Gerenciador de Placas").clicked() {
                            open_boards = true;
                        }
                        return;
                    };
                    let c = cli.display().to_string();
                    ui.horizontal(|ui| {
                        let r = ui.add(TextEdit::singleline(&mut self.libs_search).hint_text("procurar biblioteca (ex.: Servo, NeoPixel)").desired_width(300.0));
                        let enter = r.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter));
                        if (ui.button("Buscar").clicked() || enter) && !self.libs_search.trim().is_empty() {
                            query = Some(false);
                        }
                        if self.libs.rx.is_some() {
                            ui.spinner();
                        }
                        ui.label(RichText::new(&self.libs.status).size(11.0).color(TEXT_DIM));
                    });
                    ui.add_space(4.0);
                    let installed_names: Vec<String> = self.libs.installed.iter().map(|l| l.name.clone()).collect();
                    egui::ScrollArea::vertical().max_height(400.0).show(ui, |ui| {
                        if !self.libs.results.is_empty() {
                            ui.label(RichText::new("Resultados").size(11.0).color(TEXT_DIM));
                            for l in &self.libs.results {
                                ui.horizontal(|ui| {
                                    ui.label(RichText::new(&l.name).strong().color(TEXT_WHITE));
                                    ui.label(RichText::new(&l.version).color(TEXT_DIM).small());
                                    ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                                        if installed_names.contains(&l.name) {
                                            ui.label(RichText::new("✓ instalada").size(11.0).color(TERM_OK));
                                        } else if ui.button("Instalar").clicked() {
                                            run = Some((vec![Step::new(c.clone(), vec!["lib".into(), "install".into(), l.name.clone()]).timeout(600)], format!("{} instalada.", l.name)));
                                        }
                                    });
                                });
                                if !l.sentence.is_empty() {
                                    ui.add(egui::Label::new(RichText::new(&l.sentence).size(11.0).color(TEXT_DIM)).truncate());
                                }
                                ui.add_space(3.0);
                            }
                            ui.separator();
                        }
                        ui.label(RichText::new("Instaladas").size(11.0).color(TEXT_DIM));
                        if self.libs.installed.is_empty() {
                            ui.label(RichText::new("Nenhuma ainda.").size(11.0).color(TEXT_MUTED));
                        }
                        for l in &self.libs.installed {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new(&l.name).strong().color(TEXT_WHITE));
                                ui.label(RichText::new(&l.version).color(TEXT_DIM).small());
                                ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                                    if ui.button("Remover").clicked() {
                                        run = Some((vec![Step::new(c.clone(), vec!["lib".into(), "uninstall".into(), l.name.clone()]).timeout(120)], format!("{} removida.", l.name)));
                                    }
                                    if ui.button("Adicionar ao código").clicked() {
                                        insert = Some(l.include.clone());
                                    }
                                });
                            });
                        }
                    });
                }
                Platform::MicroPython => {
                    let mp = tools::pip_tool("mpremote");
                    let port = self.port.clone().or_else(|| self.det.ports.iter().find(|p| p.board_id.is_some()).map(|p| p.name.clone()));
                    egui::ScrollArea::vertical().max_height(400.0).show(ui, |ui| {
                        let own = libraries::micropython_list();
                        ui.label(RichText::new("Bibliotecas da IDE (enviadas para /lib da placa)").size(11.0).color(TEXT_DIM));
                        if own.is_empty() {
                            ui.label(RichText::new(format!("Nenhuma em {}", libraries::micropython_root().display())).size(11.0).color(TEXT_MUTED));
                        }
                        for l in own {
                            let name = libraries::module_name(&l);
                            ui.horizontal(|ui| {
                                ui.label(RichText::new(&name).strong().color(TEXT_WHITE));
                                ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                                    if ui.add_enabled(mp.is_some() && port.is_some(), egui::Button::new("Enviar à placa")).clicked() {
                                        send_mp = Some(l.clone());
                                    }
                                    if ui.button("Adicionar ao código").clicked() {
                                        insert = Some(format!("import {name}"));
                                    }
                                });
                            });
                        }
                        ui.separator();
                        ui.label(RichText::new("Catálogo micropython-lib (mpremote mip install)").size(11.0).color(TEXT_DIM));
                        for (name, desc) in libraries::MICROPYTHON_LIB {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new(*name).strong().color(TEXT_WHITE));
                                ui.label(RichText::new(*desc).color(TEXT_DIM));
                                ui.with_layout(egui::Layout::right_to_left(Align::Center), |ui| {
                                    if ui.add_enabled(mp.is_some() && port.is_some(), egui::Button::new("Instalar")).clicked() {
                                        run = Some((
                                            vec![Step::new(mp.clone().unwrap().display().to_string(), vec!["connect".into(), port.clone().unwrap(), "mip".into(), "install".into(), name.to_string()]).timeout(180)],
                                            format!("{name} instalada na placa."),
                                        ));
                                    }
                                    if ui.button("Adicionar ao código").clicked() {
                                        insert = Some(format!("import {}", name.split('.').next().unwrap_or(name)).replace("import umqtt", "from umqtt import simple"));
                                    }
                                });
                            });
                        }
                    });
                    if mp.is_none() {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new("mpremote não instalado.").color(TERM_ERR));
                            if ui.button("Abrir o Gerenciador de Placas").clicked() {
                                open_boards = true;
                            }
                        });
                    } else if port.is_none() {
                        ui.label(RichText::new("Conecte a placa para instalar nela.").color(TEXT_DIM));
                    }
                }
            }
        });
        if open_boards {
            self.open_board_manager();
        }
        if let Some(f) = manual {
            self.install_library_manual(f);
        }
        if let Some(i) = query {
            self.libs_query(i);
        }
        if let Some(l) = send_mp {
            self.send_mp_lib(&l);
        }
        if let Some(line) = insert {
            self.insert_include(&line);
        }
        if let Some((steps, ok)) = run {
            if let Some(s) = self.serial.as_ref().map(|s| s.port.clone()) {
                if self.port.as_deref() == Some(s.as_str()) {
                    self.serial = None;
                }
            }
            self.show_bottom = true;
            self.bottom_tab = BottomTab::Terminal;
            self.start_steps(steps, "bibliotecas".into(), ok);
            self.after_done = Some(Box::new(|app: &mut AlphaApp, _| app.libs.loaded = false));
        }
        if !open {
            self.libs_open = false;
        }
    }
}
