# Limit Photos Shooting

Aplicação desktop que detecta fotos tiradas no mesmo segundo (burst/rajada), redistribui os horários EXIF para respeitar um limite máximo de disparos por segundo e distribui fotos em subpastas.

## Como Funciona

### Análise e Redistribuição de Horários

1. **Análise** — Selecione uma pasta contendo fotos. O app lê os metadados EXIF (DateTimeOriginal) de cada imagem e agrupa por segundo. A varredura é feita pasta a pasta (principal + subpastas), sem travar a interface.
2. **Detecção** — Exibe todos os segundos que possuem mais fotos do que o limite configurado (padrão: 12 disparos/segundo). O checkbox "Incluir exatos" permite incluir ou não segundos que tenham exatamente o valor do limite.
3. **Redistribuição** — Para cada segundo excedente, as fotos extras têm seu horário EXIF incrementado em +1 segundo sucessivamente, até que nenhum segundo ultrapasse o limite.

### Distribuição em Subpastas

4. **Distribuir** — Move as fotos da pasta selecionada para subpastas numeradas (`Parte_001`, `Parte_002`, …), com uma quantidade configurável de fotos por pasta (padrão: 500).
5. **Manter mesmo segundo junto** — Checkbox (marcado por padrão) que garante que fotos tiradas no mesmo segundo nunca sejam separadas em subpastas diferentes.

### Formatos suportados para leitura

`.jpg`, `.jpeg`, `.tiff`, `.tif`, `.cr2`, `.nef`, `.arw`, `.dng`, `.orf`, `.rw2`

### Formatos suportados para escrita EXIF

`.jpg`, `.jpeg`, `.tiff`, `.tif`

---

## Como Executar

### Pré-requisitos

- Python 3.9+
- Tkinter (já incluso na maioria das instalações Python)

### Instalação

```bash
# Clone o repositório
git clone https://github.com/seu-usuario/ms-limit-photos-shooting.git
cd ms-limit-photos-shooting

# Crie um ambiente virtual (recomendado)
python -m venv venv
source venv/bin/activate  # Linux/macOS
venv\Scripts\activate     # Windows

# Instale as dependências
pip install -r requirements.txt
```

### Execução

```bash
python app.py
```

---

## Como Criar um Executável

Utilize o [PyInstaller](https://pyinstaller.org/) para gerar um executável standalone.

### Script de Build (qualquer plataforma)

```bash
pip install pyinstaller
python build.py
```

### Ou manualmente:

#### Windows

```bash
pyinstaller --onefile --windowed --name "LimitPhotosShooting" app.py
```

O executável será gerado em `dist/LimitPhotosShooting.exe`.

#### Linux

```bash
pyinstaller --onefile --name "LimitPhotosShooting" app.py
```

O executável será gerado em `dist/LimitPhotosShooting`.

> **Nota:** No Linux, certifique-se de ter o `tkinter` instalado no sistema:
> ```bash
> # Debian/Ubuntu
> sudo apt install python3-tk
> # Fedora
> sudo dnf install python3-tkinter
> ```

#### macOS

```bash
pyinstaller --onefile --windowed --name "LimitPhotosShooting" app.py
```

O executável (`.app`) será gerado em `dist/LimitPhotosShooting.app`.

> **Nota:** O PyInstaller não suporta cross-compilation. Cada executável deve ser gerado na própria plataforma alvo.

---

## Estrutura do Projeto

```
├── app.py                  # Código principal da aplicação
├── build.py                # Script para gerar executável via PyInstaller
├── generate_test_data.py   # Gera 1000 fotos de teste com EXIF
├── requirements.txt        # Dependências Python
└── README.md               # Este arquivo
```

## Dependências

| Pacote   | Função                          |
|----------|---------------------------------|
| Pillow   | Leitura de imagens e EXIF       |
| piexif   | Escrita/modificação de dados EXIF |
