import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from collections import defaultdict
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from PIL import Image
from PIL.ExifTags import TAGS
import piexif


PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".tiff", ".tif", ".cr2", ".nef", ".arw", ".dng", ".orf", ".rw2"}


def get_exif_datetime(filepath):
    try:
        with Image.open(filepath) as img:
            exif_data = img._getexif()
            if exif_data:
                for tag_id, value in exif_data.items():
                    tag_name = TAGS.get(tag_id, tag_id)
                    if tag_name == "DateTimeOriginal":
                        return value
    except Exception:
        pass
    return None


def scan_photos(folder_path, progress_callback=None):
    photos_by_second = defaultdict(list)
    files = []

    for root, _, filenames in os.walk(folder_path):
        for fname in filenames:
            if os.path.splitext(fname)[1].lower() in PHOTO_EXTENSIONS:
                files.append(os.path.join(root, fname))

    total = len(files)

    def process_file(filepath):
        dt_str = get_exif_datetime(filepath)
        if dt_str:
            second_key = dt_str.strip()
            return (second_key, filepath)
        return None

    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as executor:
        futures = {executor.submit(process_file, f): f for f in files}
        for i, future in enumerate(as_completed(futures), 1):
            result = future.result()
            if result:
                key, path = result
                photos_by_second[key].append(path)
            if progress_callback:
                progress_callback(i, total)

    return photos_by_second


EXIF_DT_FMT = "%Y:%m:%d %H:%M:%S"


def set_exif_datetime(filepath, new_dt_str):
    ext = os.path.splitext(filepath)[1].lower()
    if ext not in {".jpg", ".jpeg", ".tiff", ".tif"}:
        return False
    try:
        exif_dict = piexif.load(filepath)
        encoded = new_dt_str.encode("ascii")
        exif_dict["Exif"][piexif.ExifIFD.DateTimeOriginal] = encoded
        exif_dict["Exif"][piexif.ExifIFD.DateTimeDigitized] = encoded
        if piexif.ImageIFD.DateTime in exif_dict["0th"]:
            exif_dict["0th"][piexif.ImageIFD.DateTime] = encoded
        exif_bytes = piexif.dump(exif_dict)
        piexif.insert(exif_bytes, filepath)
        return True
    except Exception as e:
        print(f"Erro ao gravar EXIF em {filepath}: {e}")
        return False


def redistribute_photos(photos_by_second, limit):
    occupation = defaultdict(list)
    for key, files in photos_by_second.items():
        occupation[key] = list(files)

    moves = []

    for key in sorted(occupation.keys()):
        files = occupation[key]
        if len(files) <= limit:
            continue
        keep = files[:limit]
        excess = files[limit:]
        occupation[key] = keep

        dt = datetime.strptime(key, EXIF_DT_FMT)
        for f in excess:
            dt += timedelta(seconds=1)
            candidate = dt.strftime(EXIF_DT_FMT)
            while len(occupation.get(candidate, [])) >= limit:
                dt += timedelta(seconds=1)
                candidate = dt.strftime(EXIF_DT_FMT)
            occupation[candidate].append(f)
            moves.append((f, candidate))

    return moves


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Detector de Disparos por Segundo")
        self.geometry("1000x700")
        self.minsize(800, 500)
        self.photos_by_second = {}
        self._build_ui()

    def _build_ui(self):
        top = ttk.Frame(self, padding=10)
        top.pack(fill=tk.X)

        ttk.Label(top, text="Pasta:").pack(side=tk.LEFT)
        self.folder_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.folder_var, width=60).pack(side=tk.LEFT, padx=(5, 5), fill=tk.X, expand=True)
        ttk.Button(top, text="Selecionar…", command=self._choose_folder).pack(side=tk.LEFT)

        ttk.Label(top, text="  Mín. disparos/s:").pack(side=tk.LEFT, padx=(10, 0))
        self.limit_var = tk.IntVar(value=12)
        spin = ttk.Spinbox(top, from_=1, to=999, textvariable=self.limit_var, width=5)
        spin.pack(side=tk.LEFT, padx=(5, 10))

        self.scan_btn = ttk.Button(top, text="Analisar", command=self._start_scan)
        self.scan_btn.pack(side=tk.LEFT)

        self.fix_btn = ttk.Button(top, text="Redistribuir Horários", command=self._start_redistribute)
        self.fix_btn.pack(side=tk.LEFT, padx=(5, 0))
        self.fix_btn.configure(state=tk.DISABLED)

        prog_frame = ttk.Frame(self, padding=(10, 0, 10, 5))
        prog_frame.pack(fill=tk.X)
        self.progress = ttk.Progressbar(prog_frame, mode="determinate")
        self.progress.pack(fill=tk.X, side=tk.LEFT, expand=True)
        self.status_var = tk.StringVar(value="Selecione uma pasta e clique em Analisar.")
        ttk.Label(prog_frame, textvariable=self.status_var).pack(side=tk.RIGHT, padx=(10, 0))

        columns = ("second", "count", "files")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", selectmode="browse")
        self.tree.heading("second", text="Data/Hora (segundo)", command=lambda: self._sort_column("second", False))
        self.tree.heading("count", text="Qtd. Fotos", command=lambda: self._sort_column("count", False))
        self.tree.heading("files", text="Arquivos")
        self.tree.column("second", width=200, anchor=tk.W)
        self.tree.column("count", width=100, anchor=tk.CENTER)
        self.tree.column("files", width=600, anchor=tk.W)

        vsb = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)

        self.tree.pack(fill=tk.BOTH, expand=True, padx=10, side=tk.LEFT)
        vsb.pack(fill=tk.Y, side=tk.LEFT, pady=(0, 10))

        bottom = ttk.Frame(self, padding=10)
        bottom.pack(fill=tk.X, side=tk.BOTTOM)
        self.summary_var = tk.StringVar()
        ttk.Label(bottom, textvariable=self.summary_var, font=("TkDefaultFont", 11, "bold")).pack(side=tk.LEFT)

        self.tree.bind("<Double-1>", self._on_double_click)

    def _choose_folder(self):
        path = filedialog.askdirectory(title="Selecione a pasta com as fotos")
        if path:
            self.folder_var.set(path)

    def _start_scan(self):
        folder = self.folder_var.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("Aviso", "Selecione uma pasta válida.")
            return

        self.scan_btn.configure(state=tk.DISABLED)
        self.tree.delete(*self.tree.get_children())
        self.summary_var.set("")
        self.progress["value"] = 0
        self.status_var.set("Escaneando…")
        self.update_idletasks()

        self.after(50, lambda: self._run_scan(folder))

    def _run_scan(self, folder):
        def on_progress(done, total):
            self.progress["maximum"] = total
            self.progress["value"] = done
            self.status_var.set(f"{done}/{total} fotos analisadas")
            self.update_idletasks()

        photos_by_second = scan_photos(folder, progress_callback=on_progress)
        self.photos_by_second = photos_by_second

        limit = self.limit_var.get()
        filtered = {k: v for k, v in photos_by_second.items() if len(v) >= limit}

        for key in sorted(filtered.keys()):
            files = filtered[key]
            names = ", ".join(os.path.basename(f) for f in sorted(files))
            self.tree.insert("", tk.END, values=(key, len(files), names))

        total_groups = len(filtered)
        total_photos = sum(len(v) for v in filtered.values())
        self.summary_var.set(
            f"{total_groups} segundo(s) com >= {limit} disparos  |  {total_photos} fotos no total"
        )
        self.status_var.set("Concluído.")
        self.scan_btn.configure(state=tk.NORMAL)
        if filtered:
            self.fix_btn.configure(state=tk.NORMAL)
        else:
            self.fix_btn.configure(state=tk.DISABLED)

    def _sort_column(self, col, reverse):
        data = [(self.tree.set(child, col), child) for child in self.tree.get_children("")]
        if col == "count":
            data.sort(key=lambda t: int(t[0]), reverse=reverse)
        else:
            data.sort(key=lambda t: t[0], reverse=reverse)
        for index, (_, child) in enumerate(data):
            self.tree.move(child, "", index)
        self.tree.heading(col, command=lambda: self._sort_column(col, not reverse))

    def _start_redistribute(self):
        if not self.photos_by_second:
            messagebox.showwarning("Aviso", "Execute a análise primeiro.")
            return

        limit = self.limit_var.get()
        moves = redistribute_photos(self.photos_by_second, limit)

        if not moves:
            messagebox.showinfo("Info", "Nenhuma foto precisa ser redistribuída.")
            return

        skipped_ext = set()
        for _, filepath in moves:
            ext = os.path.splitext(filepath)[1].lower()
            if ext not in {".jpg", ".jpeg", ".tiff", ".tif"}:
                skipped_ext.add(ext)

        msg = (
            f"{len(moves)} foto(s) terão o horário EXIF alterado.\n"
            "Esta operação modifica os arquivos originais.\n\n"
        )
        if skipped_ext:
            msg += (
                f"Arquivos com extensão {', '.join(skipped_ext)} serão ignorados "
                "(somente JPG/TIFF suportados para escrita).\n\n"
            )
        msg += "Deseja continuar?"

        if not messagebox.askyesno("Confirmar Redistribuição", msg):
            return

        self.scan_btn.configure(state=tk.DISABLED)
        self.fix_btn.configure(state=tk.DISABLED)
        self.progress["value"] = 0
        self.progress["maximum"] = len(moves)
        self.status_var.set("Redistribuindo…")
        self.update_idletasks()

        success = 0
        fail = 0
        for i, (filepath, new_dt) in enumerate(moves, 1):
            if set_exif_datetime(filepath, new_dt):
                success += 1
            else:
                fail += 1
            self.progress["value"] = i
            self.status_var.set(f"{i}/{len(moves)} fotos processadas")
            self.update_idletasks()

        result_msg = f"Redistribuição concluída!\n\n{success} foto(s) alterada(s) com sucesso."
        if fail:
            result_msg += f"\n{fail} foto(s) não puderam ser alteradas."
        messagebox.showinfo("Resultado", result_msg)

        self.status_var.set("Re-analisando…")
        self.update_idletasks()
        folder = self.folder_var.get().strip()
        if folder and os.path.isdir(folder):
            self.tree.delete(*self.tree.get_children())
            self.after(50, lambda: self._run_scan(folder))
        else:
            self.scan_btn.configure(state=tk.NORMAL)

    def _on_double_click(self, event):
        item = self.tree.selection()
        if not item:
            return
        files_str = self.tree.set(item[0], "files")
        detail = tk.Toplevel(self)
        detail.title("Arquivos no segundo selecionado")
        detail.geometry("700x400")
        text = tk.Text(detail, wrap=tk.WORD, padx=10, pady=10)
        text.pack(fill=tk.BOTH, expand=True)
        for name in files_str.split(", "):
            text.insert(tk.END, name.strip() + "\n")
        text.configure(state=tk.DISABLED)


if __name__ == "__main__":
    app = App()
    app.mainloop()
