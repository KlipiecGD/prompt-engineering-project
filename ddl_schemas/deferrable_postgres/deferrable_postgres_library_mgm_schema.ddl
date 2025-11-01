-- Drop existing ENUM types first (safe re-creation)
DROP TYPE IF EXISTS book_format_enum CASCADE;
DROP TYPE IF EXISTS gender_enum CASCADE;
DROP TYPE IF EXISTS membership_type_enum CASCADE;
DROP TYPE IF EXISTS account_status_enum CASCADE;
DROP TYPE IF EXISTS book_condition_enum CASCADE;
DROP TYPE IF EXISTS loan_status_enum CASCADE;

-- Create ENUM types
CREATE TYPE book_format_enum AS ENUM ('Hardcover', 'Paperback', 'E-book', 'Audiobook');
CREATE TYPE gender_enum AS ENUM ('Male', 'Female', 'Other');
CREATE TYPE membership_type_enum AS ENUM ('Regular', 'Premium', 'Student', 'Senior');
CREATE TYPE account_status_enum AS ENUM ('Active', 'Inactive', 'Suspended', 'Closed');
CREATE TYPE book_condition_enum AS ENUM ('New', 'Good', 'Fair', 'Poor');
CREATE TYPE loan_status_enum AS ENUM ('Checked Out', 'Returned', 'Overdue', 'Lost', 'Renewed');

-- Create the 'Authors' table
CREATE TABLE Authors (
    author_id SERIAL PRIMARY KEY,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    birth_date DATE,
    death_date DATE,
    nationality VARCHAR(100),
    biography TEXT
);

-- Create the 'Publishers' table
CREATE TABLE Publishers (
    publisher_id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    address VARCHAR(255),
    city VARCHAR(100),
    state VARCHAR(50),
    zip_code VARCHAR(10),
    country VARCHAR(100),
    contact_email VARCHAR(255),
    contact_phone VARCHAR(20)
);

-- Create the 'Books' table
CREATE TABLE Books (
    book_id SERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    author_id INT NOT NULL REFERENCES Authors(author_id) ON DELETE CASCADE,
    publisher_id INT NOT NULL REFERENCES Publishers(publisher_id) ON DELETE CASCADE,
    isbn VARCHAR(20) UNIQUE NOT NULL,
    publication_date DATE,
    genre VARCHAR(100),
    edition VARCHAR(50),
    number_of_pages INT,
    language VARCHAR(50),
    format book_format_enum
);

-- Create the 'Library_Branches' table
CREATE TABLE Library_Branches (
    branch_id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    address VARCHAR(255) NOT NULL,
    city VARCHAR(100) NOT NULL,
    state VARCHAR(50) NOT NULL,
    zip_code VARCHAR(10),
    phone_number VARCHAR(20),
    manager_id INT, -- FK to Employees
    opening_hours VARCHAR(255)
);

-- Create the 'Library_Members' table
CREATE TABLE Library_Members (
    member_id SERIAL PRIMARY KEY,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    date_of_birth DATE,
    gender gender_enum,
    address VARCHAR(255),
    city VARCHAR(100),
    state VARCHAR(50),
    zip_code VARCHAR(10),
    email VARCHAR(255) UNIQUE NOT NULL,
    phone_number VARCHAR(20),
    join_date DATE NOT NULL,
    membership_type membership_type_enum,
    account_status account_status_enum DEFAULT 'Active'
);

-- Create the 'Book_Inventory' table
CREATE TABLE Book_Inventory (
    inventory_id SERIAL PRIMARY KEY,
    book_id INT NOT NULL REFERENCES Books(book_id) ON DELETE CASCADE,
    branch_id INT NOT NULL REFERENCES Library_Branches(branch_id) ON DELETE CASCADE,
    quantity INT NOT NULL,
    available_quantity INT NOT NULL,
    condition book_condition_enum
);

-- Create the 'Book_Loans' table
CREATE TABLE Book_Loans (
    loan_id SERIAL PRIMARY KEY,
    member_id INT NOT NULL REFERENCES Library_Members(member_id) ON DELETE CASCADE,
    inventory_id INT NOT NULL REFERENCES Book_Inventory(inventory_id) ON DELETE CASCADE,
    loan_date TIMESTAMP NOT NULL,
    due_date DATE NOT NULL,
    return_date TIMESTAMP,
    loan_status loan_status_enum DEFAULT 'Checked Out',
    fine_amount NUMERIC(10, 2) DEFAULT 0
);

-- Create the 'Departments' table
CREATE TABLE Departments (
    department_id SERIAL PRIMARY KEY,
    name VARCHAR(100),
    location VARCHAR(255),
    manager_id INT  -- FK to Employees (added later)
);

-- Create the 'Employees' table
CREATE TABLE Employees (
    employee_id SERIAL PRIMARY KEY,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    job_title VARCHAR(100),
    department_id INT REFERENCES Departments(department_id) ON DELETE SET NULL,
    branch_id INT REFERENCES Library_Branches(branch_id) ON DELETE SET NULL,
    email VARCHAR(255),
    phone_number VARCHAR(20),
    hire_date DATE
);

-- Add foreign keys referencing Employees after both tables exist
ALTER TABLE Departments
ADD CONSTRAINT FK_Departments_ManagerID
FOREIGN KEY (manager_id) REFERENCES Employees(employee_id) ON DELETE SET NULL;

ALTER TABLE Library_Branches
ADD CONSTRAINT FK_Library_Branches_ManagerID
FOREIGN KEY (manager_id) REFERENCES Employees(employee_id) ON DELETE SET NULL;
