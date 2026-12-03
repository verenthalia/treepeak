import argparse
from getpass import getpass
from auth import register,account_count
from db import check_database, migrate_cluster_columns

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('command',choices=['create-admin','db-check','rapikan-hasil-cluster'])
    a=p.parse_args()
    if a.command=='db-check':
        print('Tabel dim/fact:',check_database(),'\nJumlah akun:',account_count())
    elif a.command == 'rapikan-hasil-cluster':
        jumlah = migrate_cluster_columns()
        print(f'hasil_cluster_country siap. Jumlah kolom yang dihapus: {jumlah}.')
    else:
        u=input('Username admin: ').strip()
        e=input('Email admin: ').strip()
        pw=getpass('Password (minimal 10 karakter): ')
        if pw!=getpass('Ulangi password: '):raise SystemExit('Password tidak cocok.')
        register(u,e,pw,'admin')
        print('Akun admin berhasil dibuat.')
