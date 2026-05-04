import os
import shutil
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


def get_folders(folder_path):
    """Retorna lista de pastas (principal + subpastas) para varredura."""
    folders = []
    for root, dirs, _ in os.walk(folder_path):
        folders.append(root)
    return folders


def get_photos_in_folder(folder_path):
    """Retorna arquivos de foto em uma única pasta (sem recursão)."""
    files = []
    try:
        for fname in os.listdir(folder_path):
            full = os.path.join(folder_path, fname)
            if os.path.isfile(full) and os.path.splitext(fname)[1].lower() in PHOTO_EXTENSIONS:
                files.append(full)
    except OSError:
        pass
    return files


def scan_folder(files, photos_by_second, progress_callback=None, offset=0, total=0):
    """Escaneia uma lista de arquivos e acumula em photos_by_second."""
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
                progress_callback(offset + i, total)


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
        self.minsize(500, 400)
        self.photos_by_second = {}
        self._build_ui()

    def _build_ui(self):
        # Linha 1: seleção de pasta
        row1 = ttk.Frame(self, padding=(10, 10, 10, 2))
        row1.pack(fill=tk.X)

        ttk.Label(row1, text="Pasta:").pack(side=tk.LEFT)
        self.folder_var = tk.StringVar()
        ttk.Entry(row1, textvariable=self.folder_var, width=40).pack(side=tk.LEFT, padx=(5, 5), fill=tk.X, expand=True)
        ttk.Button(row1, text="Selecionar…", command=self._choose_folder).pack(side=tk.LEFT)

        # Linha 2: opções e botões de ação
        row2 = ttk.Frame(self, padding=(10, 2, 10, 5))
        row2.pack(fill=tk.X)

        ttk.Label(row2, text="Mín. disparos/s:").pack(side=tk.LEFT)
        self.limit_var = tk.IntVar(value=12)
        spin = ttk.Spinbox(row2, from_=1, to=999, textvariable=self.limit_var, width=5)
        spin.pack(side=tk.LEFT, padx=(5, 10))

        self.include_exact_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            row2,
            text="Incluir exatos",
            variable=self.include_exact_var,
        ).pack(side=tk.LEFT, padx=(0, 10))

        self.scan_btn = ttk.Button(row2, text="Analisar", command=self._start_scan)
        self.scan_btn.pack(side=tk.LEFT)

        self.fix_btn = ttk.Button(row2, text="Redistribuir Horários", command=self._start_redistribute)
        self.fix_btn.pack(side=tk.LEFT, padx=(5, 0))
        self.fix_btn.configure(state=tk.DISABLED)

        # Separador e linha 3: distribuição em subpastas
        sep = ttk.Separator(self, orient=tk.HORIZONTAL)
        sep.pack(fill=tk.X, padx=10, pady=(2, 2))

        row3 = ttk.Frame(self, padding=(10, 2, 10, 5))
        row3.pack(fill=tk.X)

        ttk.Label(row3, text="Distribuir em subpastas:").pack(side=tk.LEFT)
        ttk.Label(row3, text="  Fotos por pasta:").pack(side=tk.LEFT, padx=(10, 0))
        self.photos_per_folder_var = tk.IntVar(value=500)
        spin_dist = ttk.Spinbox(row3, from_=1, to=99999, textvariable=self.photos_per_folder_var, width=6)
        spin_dist.pack(side=tk.LEFT, padx=(5, 10))

        self.keep_same_second_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            row3,
            text="Não separar fotos do mesmo segundo",
            variable=self.keep_same_second_var,
        ).pack(side=tk.LEFT, padx=(5, 10))

        self.dist_btn = ttk.Button(row3, text="Distribuir", command=self._start_distribute)
        self.dist_btn.pack(side=tk.LEFT)

        prog_frame = ttk.Frame(self, padding=(10, 0, 10, 2))
        prog_frame.pack(fill=tk.X)
        self.progress = ttk.Progressbar(prog_frame, mode="determinate")
        self.progress.pack(fill=tk.X, expand=True)

        status_frame = ttk.Frame(self, padding=(10, 0, 10, 5))
        status_frame.pack(fill=tk.X)
        self.status_var = tk.StringVar(value="Selecione uma pasta e clique em Analisar.")
        ttk.Label(status_frame, textvariable=self.status_var).pack(side=tk.LEFT)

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

        # Bottom precisa ser empacotado ANTES da tree para ficar abaixo
        bottom = ttk.Frame(self, padding=10)
        bottom.pack(fill=tk.X, side=tk.BOTTOM)
        self.summary_var = tk.StringVar()
        ttk.Label(bottom, textvariable=self.summary_var, font=("TkDefaultFont", 11, "bold")).pack(side=tk.LEFT)

        self.tree.pack(fill=tk.BOTH, expand=True, padx=10, side=tk.LEFT)
        vsb.pack(fill=tk.Y, side=tk.LEFT, pady=(0, 10))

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

        self.photos_by_second = defaultdict(list)
        self._scan_folders = get_folders(folder)
        self._scan_folder_index = 0
        self._scan_processed = 0
        # Conta total de fotos em todas as pastas
        self._scan_total = 0
        for f in self._scan_folders:
            self._scan_total += len(get_photos_in_folder(f))
        self.progress["maximum"] = self._scan_total
        self.after(10, self._scan_next_folder)

    def _scan_next_folder(self):
        if self._scan_folder_index >= len(self._scan_folders):
            self._finish_scan()
            return

        current_folder = self._scan_folders[self._scan_folder_index]
        files = get_photos_in_folder(current_folder)
        self._scan_folder_index += 1

        if not files:
            self.after(1, self._scan_next_folder)
            return

        self.status_var.set(
            f"{self._scan_processed}/{self._scan_total} fotos analisadas — "
            f"Pasta {self._scan_folder_index}/{len(self._scan_folders)}"
        )
        self.update_idletasks()

        def on_progress(done, total):
            self.progress["value"] = done
            self.status_var.set(
                f"{done}/{total} fotos analisadas — "
                f"Pasta {self._scan_folder_index}/{len(self._scan_folders)}"
            )
            self.update_idletasks()

        scan_folder(
            files,
            self.photos_by_second,
            progress_callback=on_progress,
            offset=self._scan_processed,
            total=self._scan_total,
        )
        self._scan_processed += len(files)

        # Agenda a próxima pasta, liberando a UI
        self.after(1, self._scan_next_folder)

    def _finish_scan(self):
        limit = self.limit_var.get()
        include_exact = self.include_exact_var.get()
        if include_exact:
            filtered = {k: v for k, v in self.photos_by_second.items() if len(v) >= limit}
        else:
            filtered = {k: v for k, v in self.photos_by_second.items() if len(v) > limit}

        for key in sorted(filtered.keys()):
            files = filtered[key]
            names = ", ".join(os.path.basename(f) for f in sorted(files))
            self.tree.insert("", tk.END, values=(key, len(files), names))

        total_groups = len(filtered)
        total_photos = sum(len(v) for v in filtered.values())
        op = ">=" if include_exact else ">"
        self.summary_var.set(
            f"{total_groups} segundo(s) com {op} {limit} disparos  |  {total_photos} fotos no total"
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
            self.photos_by_second = defaultdict(list)
            self._scan_folders = get_folders(folder)
            self._scan_folder_index = 0
            self._scan_processed = 0
            self._scan_total = 0
            for f in self._scan_folders:
                self._scan_total += len(get_photos_in_folder(f))
            self.progress["maximum"] = self._scan_total
            self.after(10, self._scan_next_folder)
        else:
            self.scan_btn.configure(state=tk.NORMAL)

    def _start_distribute(self):
        folder = self.folder_var.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("Aviso", "Selecione uma pasta válida.")
            return

        per_folder = self.photos_per_folder_var.get()
        keep_same_second = self.keep_same_second_var.get()

        # Coleta todas as fotos da pasta principal (sem subpastas criadas)
        all_files = []
        for fname in os.listdir(folder):
            full = os.path.join(folder, fname)
            if os.path.isfile(full) and os.path.splitext(fname)[1].lower() in PHOTO_EXTENSIONS:
                all_files.append(full)

        if not all_files:
            messagebox.showinfo("Info", "Nenhuma foto encontrada na pasta selecionada.")
            return

        # Ordena por data EXIF para agrupar corretamente
        def get_sort_key(filepath):
            dt = get_exif_datetime(filepath)
            return dt if dt else ""

        self.status_var.set("Lendo metadados para ordenação…")
        self.update_idletasks()
        all_files.sort(key=get_sort_key)

        # Agrupa por segundo para respeitar o checkbox
        if keep_same_second:
            groups = []  # lista de listas
            current_group_key = None
            current_group = []
            for f in all_files:
                key = get_exif_datetime(f) or ""
                key = key.strip()
                if key == current_group_key:
                    current_group.append(f)
                else:
                    if current_group:
                        groups.append(current_group)
                    current_group = [f]
                    current_group_key = key
            if current_group:
                groups.append(current_group)
        else:
            groups = [[f] for f in all_files]

        # Distribui em subpastas
        subfolders = []
        current_subfolder_files = []
        subfolder_index = 1

        for group in groups:
            # Se adicionar este grupo ultrapassa o limite e já tem algo na pasta atual
            if current_subfolder_files and len(current_subfolder_files) + len(group) > per_folder:
                subfolders.append(current_subfolder_files)
                current_subfolder_files = []
                subfolder_index += 1
            current_subfolder_files.extend(group)

        if current_subfolder_files:
            subfolders.append(current_subfolder_files)

        if len(subfolders) <= 1:
            messagebox.showinfo("Info", "Todas as fotos cabem em uma única pasta. Nada a fazer.")
            return

        msg = (
            f"{len(all_files)} foto(s) serão distribuídas em {len(subfolders)} subpasta(s).\n"
            f"As subpastas serão criadas dentro de:\n{folder}\n\n"
            "Deseja continuar?"
        )
        if not messagebox.askyesno("Confirmar Distribuição", msg):
            return

        self.dist_btn.configure(state=tk.DISABLED)
        self.progress["value"] = 0
        self.progress["maximum"] = len(all_files)
        self.status_var.set("Distribuindo…")
        self.update_idletasks()

        moved = 0
        for idx, files in enumerate(subfolders, 1):
            subfolder_name = f"Parte_{idx:03d}"
            subfolder_path = os.path.join(folder, subfolder_name)
            os.makedirs(subfolder_path, exist_ok=True)
            for f in files:
                dest = os.path.join(subfolder_path, os.path.basename(f))
                shutil.move(f, dest)
                moved += 1
                self.progress["value"] = moved
                self.status_var.set(f"{moved}/{len(all_files)} fotos movidas")
                self.update_idletasks()

        messagebox.showinfo(
            "Concluído",
            f"{moved} foto(s) distribuídas em {len(subfolders)} subpasta(s)."
        )
        self.status_var.set("Distribuição concluída.")
        self.dist_btn.configure(state=tk.NORMAL)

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
