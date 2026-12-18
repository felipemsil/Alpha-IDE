//! Monitor serial: thread que lê a porta e manda linhas; escrita pelo canal.
use crossbeam_channel::{Receiver, Sender, unbounded};
use std::io::{Read, Write};
use std::time::Duration;

pub const BAUDS: [u32; 10] = [300, 1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400];

pub enum SerialEvent {
    Line(String),
    Error(String),
    Closed,
}

pub struct SerialConn {
    pub port: String,
    pub baud: u32,
    tx: Sender<Vec<u8>>,
    pub events: Receiver<SerialEvent>,
    stop: Sender<()>,
}

impl SerialConn {
    pub fn open(port: &str, baud: u32) -> Result<SerialConn, String> {
        let mut sp = serialport::new(port, baud)
            .timeout(Duration::from_millis(50))
            .open()
            .map_err(|e| format!("Não foi possível abrir {port}: {e}"))?;
        let (tx, wrx) = unbounded::<Vec<u8>>();
        let (etx, events) = unbounded();
        let (stop, srx) = unbounded::<()>();
        std::thread::spawn(move || {
            let mut buf = [0u8; 1024];
            let mut acc: Vec<u8> = Vec::new();
            loop {
                if srx.try_recv().is_ok() {
                    break;
                }
                while let Ok(data) = wrx.try_recv() {
                    if let Err(e) = sp.write_all(&data) {
                        let _ = etx.send(SerialEvent::Error(e.to_string()));
                    }
                }
                match sp.read(&mut buf) {
                    Ok(0) => {}
                    Ok(n) => {
                        acc.extend_from_slice(&buf[..n]);
                        while let Some(i) = acc.iter().position(|b| *b == b'\n') {
                            let line: Vec<u8> = acc.drain(..=i).collect();
                            let s = String::from_utf8_lossy(&line).trim_end_matches(['\r', '\n']).to_string();
                            let _ = etx.send(SerialEvent::Line(s));
                        }
                        if acc.len() > 4096 {
                            let s = String::from_utf8_lossy(&acc).to_string();
                            acc.clear();
                            let _ = etx.send(SerialEvent::Line(s));
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::TimedOut => {}
                    Err(e) => {
                        let _ = etx.send(SerialEvent::Error(e.to_string()));
                        break;
                    }
                }
            }
            let _ = etx.send(SerialEvent::Closed);
        });
        Ok(SerialConn { port: port.to_string(), baud, tx, events, stop })
    }

    pub fn send(&self, data: &[u8]) {
        let _ = self.tx.send(data.to_vec());
    }

    pub fn close(&self) {
        let _ = self.stop.send(());
    }
}

impl Drop for SerialConn {
    fn drop(&mut self) {
        self.close();
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum LineEnding {
    None,
    Nl,
    Cr,
    CrNl,
}

impl LineEnding {
    pub const ALL: [LineEnding; 4] = [LineEnding::None, LineEnding::Nl, LineEnding::Cr, LineEnding::CrNl];
    pub fn label(self) -> &'static str {
        match self {
            LineEnding::None => "Sem fim de linha",
            LineEnding::Nl => "Nova linha",
            LineEnding::Cr => "Retorno de carro",
            LineEnding::CrNl => "NL e CR",
        }
    }
    pub fn bytes(self) -> &'static [u8] {
        match self {
            LineEnding::None => b"",
            LineEnding::Nl => b"\n",
            LineEnding::Cr => b"\r",
            LineEnding::CrNl => b"\r\n",
        }
    }
}
