import tkinter as tk
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from ttkbootstrap.dialogs import Messagebox
import sqlite3
import datetime

# --- Database Backend ---
DB_FILE = "library.db"

def connect_db():
    return sqlite3.connect(DB_FILE)

def setup_database():
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Books (
        BookID INTEGER PRIMARY KEY AUTOINCREMENT,
        Title TEXT NOT NULL,
        Author TEXT NOT NULL,
        Genre TEXT,
        Quantity INTEGER NOT NULL CHECK(Quantity >= 0)
    );
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Members (
        MemberID INTEGER PRIMARY KEY AUTOINCREMENT,
        Name TEXT NOT NULL,
        Email TEXT NOT NULL UNIQUE
    );
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Checkouts (
        CheckoutID INTEGER PRIMARY KEY AUTOINCREMENT,
        BookID INTEGER,
        MemberID INTEGER,
        CheckoutDate TEXT NOT NULL,
        DueDate TEXT NOT NULL,
        ReturnDate TEXT,
        FOREIGN KEY (BookID) REFERENCES Books(BookID),
        FOREIGN KEY (MemberID) REFERENCES Members(MemberID)
    );
    ''')
    conn.commit()
    conn.close()

# --- Dashboard Stats ---
def get_dashboard_stats_db():
    conn = connect_db()
    cursor = conn.cursor()
    today = datetime.date.today().isoformat()

    cursor.execute("SELECT SUM(Quantity) FROM Books")
    total_books = cursor.fetchone()[0] or 0

    cursor.execute("SELECT COUNT(MemberID) FROM Members")
    total_members = cursor.fetchone()[0] or 0

    cursor.execute("SELECT COUNT(CheckoutID) FROM Checkouts WHERE ReturnDate IS NULL")
    on_loan = cursor.fetchone()[0] or 0

    cursor.execute("SELECT COUNT(CheckoutID) FROM Checkouts WHERE ReturnDate IS NULL AND DueDate < ?", (today,))
    overdue = cursor.fetchone()[0] or 0

    conn.close()
    return {
        "total_books": total_books,
        "total_members": total_members,
        "on_loan": on_loan,
        "overdue": overdue
    }

# --- Book Functions ---
def add_book_db(title, author, genre, quantity):
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO Books (Title, Author, Genre, Quantity) VALUES (?, ?, ?, ?)",
                   (title, author, genre, quantity))
    conn.commit()
    conn.close()

def get_all_books_db():
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Books ORDER BY Title")
    data = cursor.fetchall()
    conn.close()
    return data

def search_books_db(term):
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Books WHERE Title LIKE ? OR Author LIKE ?", (f'%{term}%', f'%{term}%'))
    data = cursor.fetchall()
    conn.close()
    return data

# --- Member Functions ---
def add_member_db(name, email):
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO Members (Name, Email) VALUES (?, ?)", (name, email))
    conn.commit()
    conn.close()

def get_all_members_db():
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Members ORDER BY Name")
    data = cursor.fetchall()
    conn.close()
    return data

# --- Checkout Functions ---
def checkout_book_db(book_id, member_id):
    conn = connect_db()
    cursor = conn.cursor()
    conn.execute("BEGIN TRANSACTION;")

    cursor.execute("SELECT Quantity FROM Books WHERE BookID = ?", (book_id,))
    book = cursor.fetchone()
    if not book:
        Messagebox.show_error("Error", f"Book ID {book_id} not found")
        conn.rollback()
        return

    if book[0] <= 0:
        Messagebox.show_warning("Out of Stock", "No copies left for this book.")
        conn.rollback()
        return

    cursor.execute("SELECT * FROM Members WHERE MemberID = ?", (member_id,))
    member = cursor.fetchone()
    if not member:
        Messagebox.show_error("Error", f"Member ID {member_id} not found")
        conn.rollback()
        return

    today = datetime.date.today()
    due = today + datetime.timedelta(days=14)

    cursor.execute("UPDATE Books SET Quantity = Quantity - 1 WHERE BookID = ?", (book_id,))
    cursor.execute("INSERT INTO Checkouts (BookID, MemberID, CheckoutDate, DueDate) VALUES (?, ?, ?, ?)",
                   (book_id, member_id, today.isoformat(), due.isoformat()))
    conn.commit()
    conn.close()
    Messagebox.show_info("Success", "Book checked out successfully.")

def return_book_db(checkout_id):
    conn = connect_db()
    cursor = conn.cursor()
    conn.execute("BEGIN TRANSACTION;")

    cursor.execute("SELECT BookID, ReturnDate FROM Checkouts WHERE CheckoutID = ?", (checkout_id,))
    checkout = cursor.fetchone()
    if not checkout:
        Messagebox.show_error("Error", "Invalid Checkout ID.")
        conn.rollback()
        return

    if checkout[1] is not None:
        Messagebox.show_warning("Already Returned", "This book has already been returned.")
        conn.rollback()
        return

    book_id = checkout[0]
    today = datetime.date.today().isoformat()

    cursor.execute("UPDATE Checkouts SET ReturnDate = ? WHERE CheckoutID = ?", (today, checkout_id))
    cursor.execute("UPDATE Books SET Quantity = Quantity + 1 WHERE BookID = ?", (book_id,))
    conn.commit()
    conn.close()
    Messagebox.show_info("Success", "Book returned successfully.")

def get_active_checkouts_db():
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute('''
    SELECT c.CheckoutID, b.Title, m.Name, c.CheckoutDate, c.DueDate
    FROM Checkouts c
    JOIN Books b ON c.BookID = b.BookID
    JOIN Members m ON c.MemberID = m.MemberID
    WHERE c.ReturnDate IS NULL
    ORDER BY c.DueDate
    ''')
    data = cursor.fetchall()
    conn.close()
    return data

def get_overdue_books_db():
    conn = connect_db()
    cursor = conn.cursor()
    today = datetime.date.today().isoformat()
    cursor.execute('''
    SELECT c.CheckoutID, b.Title, m.Name, c.DueDate
    FROM Checkouts c
    JOIN Books b ON c.BookID = b.BookID
    JOIN Members m ON c.MemberID = m.MemberID
    WHERE c.ReturnDate IS NULL AND c.DueDate < ?
    ORDER BY c.DueDate
    ''', (today,))
    data = cursor.fetchall()
    conn.close()
    return data

# --- GUI ---
class LibraryApp(ttk.Window):
    def __init__(self):
        super().__init__(themename="lumen")
        self.title("Library Management System")
        self.geometry("950x700")

        container = ttk.Frame(self, padding=10)
        container.pack(fill="both", expand=True)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self.frames = {}
        for F in (DashboardPage, BookPage, MemberPage, CheckoutPage, OverduePage):
            page = F(parent=container, controller=self)
            self.frames[F.__name__] = page
            page.grid(row=0, column=0, sticky="nsew")

        self.show_frame("DashboardPage")

    def show_frame(self, name):
        frame = self.frames[name]
        if hasattr(frame, "refresh_data"):
            frame.refresh_data()
        frame.tkraise()

# --- Dashboard ---
class DashboardPage(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller

        ttk.Label(self, text="Library Dashboard", font=("Arial", 26, "bold"), bootstyle=PRIMARY).pack(pady=20)
        self.stats_labels = {}

        self.cards = ttk.Frame(self)
        self.cards.pack(pady=20)
        for title, color in [("Total Books", PRIMARY), ("Members", INFO), ("On Loan", SUCCESS), ("Overdue", DANGER)]:
            card = ttk.Labelframe(self.cards, text=title, bootstyle=color, padding=15)
            lbl = ttk.Label(card, text="0", font=("Arial", 30, "bold"))
            lbl.pack()
            self.stats_labels[title] = lbl
            card.pack(side=LEFT, expand=True, fill=BOTH, padx=10)

        nav = ttk.Frame(self)
        nav.pack(pady=40)
        ttk.Button(nav, text="Books", command=lambda: controller.show_frame("BookPage"), bootstyle="primary-outline").grid(row=0, column=0, padx=10)
        ttk.Button(nav, text="Members", command=lambda: controller.show_frame("MemberPage"), bootstyle="info-outline").grid(row=0, column=1, padx=10)
        ttk.Button(nav, text="Checkouts", command=lambda: controller.show_frame("CheckoutPage"), bootstyle="success-outline").grid(row=0, column=2, padx=10)
        ttk.Button(nav, text="Overdue", command=lambda: controller.show_frame("OverduePage"), bootstyle="danger-outline").grid(row=0, column=3, padx=10)

    def refresh_data(self):
        stats = get_dashboard_stats_db()
        self.stats_labels["Total Books"].config(text=stats["total_books"])
        self.stats_labels["Members"].config(text=stats["total_members"])
        self.stats_labels["On Loan"].config(text=stats["on_loan"])
        self.stats_labels["Overdue"].config(text=stats["overdue"])

# --- Books ---
class BookPage(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller

        ttk.Label(self, text="Book Management", font=("Arial", 22, "bold")).pack(pady=15)

        form = ttk.Labelframe(self, text="Add Book", padding=10)
        form.pack(fill=X, padx=10)

        ttk.Label(form, text="Title:").grid(row=0, column=0)
        self.title = ttk.Entry(form, width=30)
        self.title.grid(row=0, column=1)

        ttk.Label(form, text="Author:").grid(row=0, column=2)
        self.author = ttk.Entry(form, width=30)
        self.author.grid(row=0, column=3)

        ttk.Label(form, text="Genre:").grid(row=1, column=0)
        self.genre = ttk.Entry(form, width=30)
        self.genre.grid(row=1, column=1)

        ttk.Label(form, text="Quantity:").grid(row=1, column=2)
        self.qty = ttk.Entry(form, width=10)
        self.qty.grid(row=1, column=3)

        ttk.Button(form, text="Add Book", command=self.add_book, bootstyle=SUCCESS).grid(row=1, column=4, padx=10)

        self.tree = ttk.Treeview(self, columns=("ID","Title","Author","Genre","Qty"), show="headings", height=15)
        for c in ("ID","Title","Author","Genre","Qty"):
            self.tree.heading(c, text=c)
        self.tree.pack(fill=BOTH, expand=True, padx=10, pady=10)

        ttk.Button(self, text="Back", command=lambda: controller.show_frame("DashboardPage"), bootstyle="secondary").pack(pady=5)

    def refresh_data(self):
        self.populate(get_all_books_db())

    def populate(self, rows):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in rows:
            self.tree.insert("", END, values=row)

    def add_book(self):
        try:
            add_book_db(self.title.get(), self.author.get(), self.genre.get(), int(self.qty.get()))
            Messagebox.show_info("Success", "Book added!")
            self.refresh_data()
        except Exception as e:
            Messagebox.show_error("Error", str(e))

# --- Members ---
class MemberPage(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        ttk.Label(self, text="Member Management", font=("Arial", 22, "bold")).pack(pady=15)

        form = ttk.Labelframe(self, text="Add Member", padding=10)
        form.pack(fill=X, padx=10)
        ttk.Label(form, text="Name:").grid(row=0, column=0)
        self.name = ttk.Entry(form, width=30)
        self.name.grid(row=0, column=1)
        ttk.Label(form, text="Email:").grid(row=0, column=2)
        self.email = ttk.Entry(form, width=30)
        self.email.grid(row=0, column=3)
        ttk.Button(form, text="Add Member", command=self.add_member, bootstyle=SUCCESS).grid(row=0, column=4, padx=10)

        self.tree = ttk.Treeview(self, columns=("ID","Name","Email"), show="headings", height=15)
        for c in ("ID","Name","Email"):
            self.tree.heading(c, text=c)
        self.tree.pack(fill=BOTH, expand=True, padx=10, pady=10)

        ttk.Button(self, text="Back", command=lambda: controller.show_frame("DashboardPage"), bootstyle="secondary").pack(pady=5)

    def refresh_data(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in get_all_members_db():
            self.tree.insert("", END, values=row)

    def add_member(self):
        try:
            add_member_db(self.name.get(), self.email.get())
            Messagebox.show_info("Success", "Member added!")
            self.refresh_data()
        except Exception as e:
            Messagebox.show_error("Error", str(e))

# --- Checkouts ---
class CheckoutPage(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        ttk.Label(self, text="Book Checkout / Return", font=("Arial", 22, "bold")).pack(pady=15)

        form = ttk.Labelframe(self, text="Checkout Book", padding=10)
        form.pack(fill=X, padx=10)
        ttk.Label(form, text="Book ID:").grid(row=0, column=0)
        self.book_id = ttk.Entry(form, width=10)
        self.book_id.grid(row=0, column=1)
        ttk.Label(form, text="Member ID:").grid(row=0, column=2)
        self.member_id = ttk.Entry(form, width=10)
        self.member_id.grid(row=0, column=3)
        ttk.Button(form, text="Checkout", command=self.checkout, bootstyle=SUCCESS).grid(row=0, column=4, padx=10)

        ret = ttk.Labelframe(self, text="Return Book", padding=10)
        ret.pack(fill=X, padx=10)
        ttk.Label(ret, text="Checkout ID:").grid(row=0, column=0)
        self.chk_id = ttk.Entry(ret, width=10)
        self.chk_id.grid(row=0, column=1)
        ttk.Button(ret, text="Return", command=self.return_book, bootstyle=INFO).grid(row=0, column=2, padx=10)

        self.tree = ttk.Treeview(self, columns=("ID","Title","Member","Checkout","Due"), show="headings", height=15)
        for c in ("ID","Title","Member","Checkout","Due"):
            self.tree.heading(c, text=c)
        self.tree.pack(fill=BOTH, expand=True, padx=10, pady=10)

        ttk.Button(self, text="Back", command=lambda: controller.show_frame("DashboardPage"), bootstyle="secondary").pack(pady=5)

    def refresh_data(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in get_active_checkouts_db():
            self.tree.insert("", END, values=row)

    def checkout(self):
        checkout_book_db(self.book_id.get(), self.member_id.get())
        self.refresh_data()

    def return_book(self):
        return_book_db(self.chk_id.get())
        self.refresh_data()

# --- Overdue ---
class OverduePage(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        ttk.Label(self, text="Overdue Books", font=("Arial", 22, "bold")).pack(pady=15)
        self.tree = ttk.Treeview(self, columns=("ID","Title","Member","Due"), show="headings", height=20)
        for c in ("ID","Title","Member","Due"):
            self.tree.heading(c, text=c)
        self.tree.pack(fill=BOTH, expand=True, padx=10, pady=10)
        ttk.Button(self, text="Back", command=lambda: controller.show_frame("DashboardPage"), bootstyle="secondary").pack(pady=5)

    def refresh_data(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        for row in get_overdue_books_db():
            self.tree.insert("", END, values=row)

# --- Run App ---
if __name__ == "__main__":
    setup_database()
    app = LibraryApp()
    app.mainloop()
