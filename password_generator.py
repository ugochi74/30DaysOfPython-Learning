import secrets
import string

print("===== SECURE PASSWORD GENERATOR =====")

while True:
    try:
        length = int(input("\nHow long should the password be? (minimum 8): "))
        if length >= 8:
            break
        print("The Password must be at least 8 characters")
    except ValueError:
        print("Invalid Input. Please enter a number.")

all_chars = string.ascii_letters + string.digits + string.punctuation
password = ''.join(secrets.choice(all_chars) for _ in range(length))

print(f"\nYour secure password is:{password}")