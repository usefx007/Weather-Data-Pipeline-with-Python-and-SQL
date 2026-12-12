"""Create a local Airflow administrator only when missing."""
import json
import os
import subprocess


def main():
    name = os.environ["AIRFLOW_ADMIN_USERNAME"]
    users = json.loads(subprocess.check_output(["airflow", "users", "list", "--output", "json"], text=True))
    if any(user["username"] == name for user in users):
        print("Airflow admin already exists; keeping its password.")
        return
    subprocess.run(["airflow", "users", "create", "--username", name,
                    "--firstname", os.environ["AIRFLOW_ADMIN_FIRSTNAME"],
                    "--lastname", os.environ["AIRFLOW_ADMIN_LASTNAME"],
                    "--role", "Admin", "--email", os.environ["AIRFLOW_ADMIN_EMAIL"],
                    "--password", os.environ["AIRFLOW_ADMIN_PASSWORD"]], check=True)


if __name__ == "__main__":
    main()
