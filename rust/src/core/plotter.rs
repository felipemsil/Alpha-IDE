//! Plotter serial: "v", "v1,v2", "nome:v,outro:v". Janela de 200 pontos por série.
pub const MAX_POINTS: usize = 200;

#[derive(Default)]
pub struct Plotter {
    pub series: Vec<(String, std::collections::VecDeque<f64>)>,
    pub paused: bool,
}

/// Interpreta uma linha; None se algum valor não for número.
pub fn parse_line(line: &str) -> Option<Vec<(String, f64)>> {
    let line = line.trim();
    if line.is_empty() {
        return None;
    }
    let mut out: Vec<(String, f64)> = Vec::new();
    for part in line.split(',') {
        if let Some((k, v)) = part.split_once(':') {
            let v: f64 = v.trim().parse().ok()?;
            let k = k.trim().to_string();
            if let Some(e) = out.iter_mut().find(|e| e.0 == k) {
                e.1 = v;
            } else {
                out.push((k, v));
            }
        } else {
            let v: f64 = part.trim().parse().ok()?;
            out.push((format!("ch{}", out.len() + 1), v));
        }
    }
    Some(out)
}

impl Plotter {
    pub fn add_line(&mut self, line: &str) {
        if self.paused {
            return;
        }
        let Some(vals) = parse_line(line) else { return };
        for (name, v) in vals {
            let idx = match self.series.iter().position(|s| s.0 == name) {
                Some(i) => i,
                None => {
                    self.series.push((name, Default::default()));
                    self.series.len() - 1
                }
            };
            let s = &mut self.series[idx].1;
            s.push_back(v);
            if s.len() > MAX_POINTS {
                s.pop_front();
            }
        }
    }
    pub fn clear(&mut self) {
        self.series.clear();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn formatos() {
        assert_eq!(parse_line("3.5").unwrap(), vec![("ch1".into(), 3.5)]);
        assert_eq!(parse_line("1, 2").unwrap(), vec![("ch1".into(), 1.0), ("ch2".into(), 2.0)]);
        assert_eq!(parse_line("temp:20,umid:60").unwrap(), vec![("temp".into(), 20.0), ("umid".into(), 60.0)]);
        assert!(parse_line("ola").is_none());
        let mut p = Plotter::default();
        for i in 0..250 {
            p.add_line(&format!("{i}"));
        }
        assert_eq!(p.series[0].1.len(), MAX_POINTS);
        assert_eq!(*p.series[0].1.front().unwrap(), 50.0);
    }
}
