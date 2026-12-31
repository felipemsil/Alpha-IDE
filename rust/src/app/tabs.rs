//! Projetos em abas, como num navegador (e como no PneumaCAD): "Início" e uma aba por projeto aberto.
//! A aba atual vive nos campos de `AlphaApp` (docs, active, project_dir, placa); as outras ficam
//! guardadas aqui e trocam de lugar com ela.
use super::*;

#[derive(Default)]
pub(super) struct ProjTab {
    /// Pasta do projeto (.alf), ou `None` para arquivos soltos.
    pub dir: Option<PathBuf>,
    pub title: String,
    pub docs: Vec<Doc>,
    pub active: usize,
    pub board_id: String,
    pub project_board: String,
}

impl AlphaApp {
    /// Está na aba Início (galeria "Seus projetos")?
    pub(super) fn on_start(&self) -> bool {
        self.cur_tab.is_none()
    }

    fn stash(&mut self, c: usize) {
        let Some(t) = self.tabs.get_mut(c) else {
            return;
        };
        t.docs = std::mem::take(&mut self.docs);
        t.active = self.active;
        t.board_id = self.settings.board_id.clone();
        t.project_board = std::mem::take(&mut self.project_board);
        t.dir = self.settings.project_dir.clone().or(t.dir.take());
        self.active = 0;
        self.completion = None;
        self.ghost = None;
    }

    fn restore(&mut self, i: usize) {
        let t = &mut self.tabs[i];
        self.docs = std::mem::take(&mut t.docs);
        self.active = t.active.min(self.docs.len().saturating_sub(1));
        self.project_board = std::mem::take(&mut t.project_board);
        if !t.board_id.is_empty() {
            self.settings.board_id = t.board_id.clone();
        }
        self.settings.project_dir = t.dir.clone();
        self.sketch_sel = t.dir.clone();
        self.cur_tab = Some(i);
        self.last_tab = Some(i);
        self.completion = None;
        self.ghost = None;
    }

    /// Vai para a aba Início, guardando o projeto atual.
    pub(super) fn go_home(&mut self) {
        if let Some(c) = self.cur_tab.take() {
            self.stash(c);
        }
    }

    pub(super) fn switch_tab(&mut self, i: usize) {
        if self.cur_tab == Some(i) || i >= self.tabs.len() {
            return;
        }
        if let Some(c) = self.cur_tab.take() {
            self.stash(c);
        }
        self.restore(i);
    }

    /// Ctrl+B: alterna entre Início e o último projeto.
    pub(super) fn toggle_home(&mut self) {
        if self.on_start() {
            if let Some(i) = self
                .last_tab
                .filter(|&i| i < self.tabs.len())
                .or(self.tabs.len().checked_sub(1))
            {
                self.switch_tab(i);
            }
        } else {
            self.go_home();
        }
    }

    /// Abre uma aba nova e vazia e passa para ela.
    pub(super) fn new_tab(&mut self, dir: Option<PathBuf>, title: String) -> usize {
        if let Some(c) = self.cur_tab.take() {
            self.stash(c);
        }
        let board_id = self.settings.board_id.clone();
        self.tabs.push(ProjTab {
            dir,
            title,
            board_id,
            ..Default::default()
        });
        let i = self.tabs.len() - 1;
        self.restore(i);
        i
    }

    /// Aba do projeto que fica nesta pasta (ou que contém este arquivo).
    pub(super) fn tab_for(&self, p: &Path) -> Option<usize> {
        self.tabs.iter().position(|t| {
            t.dir
                .as_deref()
                .is_some_and(|d| same_file(d, p) || p.starts_with(d))
        })
    }

    pub(super) fn tab_dirty(&self, i: usize) -> bool {
        if self.cur_tab == Some(i) {
            self.docs.iter().any(|d| d.dirty())
        } else {
            self.tabs
                .get(i)
                .is_some_and(|t| t.docs.iter().any(|d| d.dirty()))
        }
    }

    /// Algum arquivo com alterações em qualquer aba?
    pub(super) fn any_dirty(&self) -> bool {
        self.docs.iter().any(|d| d.dirty())
            || self.tabs.iter().any(|t| t.docs.iter().any(|d| d.dirty()))
    }

    /// Salva tudo, em todas as abas.
    pub(super) fn save_everything(&mut self) {
        self.save_all();
        let cur = self.cur_tab;
        for i in 0..self.tabs.len() {
            if Some(i) != cur
                && self.tabs[i]
                    .docs
                    .iter()
                    .any(|d| d.dirty() && d.path.is_some())
            {
                self.switch_tab(i);
                self.save_all();
            }
        }
        match cur {
            Some(c) => self.switch_tab(c),
            None => self.go_home(),
        }
    }

    pub(super) fn all_open_files(&self) -> Vec<PathBuf> {
        self.docs
            .iter()
            .chain(self.tabs.iter().flat_map(|t| t.docs.iter()))
            .filter_map(|d| d.path.clone())
            .collect()
    }

    /// Grava de volta no .alf o que mudou nas pastas de trabalho dos projetos abertos (arquivos
    /// salvos, .bin/.hex gerados, arquivos copiados da placa). Sem `now`, confere a cada 2 s.
    pub(super) fn sync_packages(&mut self, now: bool) {
        if !now && self.last_sync.elapsed() < std::time::Duration::from_secs(2) {
            return;
        }
        // Enquanto um comando do Git roda, os arquivos de .git/ mudam: grava quando ele terminar.
        if !now && self.running.as_ref().is_some_and(|r| r.tag == "git") {
            return;
        }
        self.last_sync = std::time::Instant::now();
        let mut dirs: Vec<PathBuf> = self.tabs.iter().filter_map(|t| t.dir.clone()).collect();
        dirs.extend(self.settings.project_dir.clone());
        dirs.sort();
        dirs.dedup();
        for d in dirs {
            if let Err(e) = alpha_ide::core::pacote::sync(&d) {
                log::error!(target: "alpha_ide::projeto", "{e}");
                self.save_status = "Erro ao gravar o .alf (veja o Log)".into();
            }
        }
    }

    /// Fecha a aba de um projeto; pergunta antes se há alterações não salvas.
    pub(super) fn close_proj_tab(&mut self, i: usize, force: bool) {
        if i >= self.tabs.len() {
            return;
        }
        if !force && self.tab_dirty(i) {
            self.confirm = Some(Confirm::CloseProject(i));
            return;
        }
        self.sync_packages(true);
        let was_current = self.cur_tab == Some(i);
        if was_current {
            self.docs.clear();
            self.project_board.clear();
            self.cur_tab = None;
        }
        self.tabs.remove(i);
        let fix = |x: Option<usize>| match x {
            Some(x) if x > i => Some(x - 1),
            Some(x) if x == i => None,
            o => o,
        };
        self.cur_tab = fix(self.cur_tab);
        self.last_tab = fix(self.last_tab);
        if was_current {
            self.settings.project_dir = None;
            // Como num navegador: vai para a aba vizinha; sem nenhuma, volta ao Início.
            if !self.tabs.is_empty() {
                let j = i.min(self.tabs.len() - 1);
                self.restore(j);
            }
        }
    }

    pub(super) fn tab_title(&self, i: usize) -> String {
        self.tabs
            .get(i)
            .map(|t| t.title.clone())
            .unwrap_or_default()
    }
}
