use std::io;
use crossterm::event::{self, Event, KeyCode};
use ratatui::{widgets::{Block, Borders, Paragraph}, DefaultTerminal};

fn run(mut terminal: DefaultTerminal) -> io::Result<()> {
    loop {
        terminal.draw(|frame| {
            let widget = Paragraph::new("Ratatui Windows 11 x64 — press 'q' to quit")
                .block(Block::default().title("aitools TUI").borders(Borders::ALL));
            frame.render_widget(widget, frame.area());
        })?;
        if let Event::Key(k) = event::read()? {
            if k.code == KeyCode::Char('q') {
                break;
            }
        }
    }
    Ok(())
}

fn main() -> io::Result<()> {
    let terminal = ratatui::init();
    let res = run(terminal);
    ratatui::restore();
    res
}
