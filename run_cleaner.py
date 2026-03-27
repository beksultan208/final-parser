from shared.storage import get_storage, close_storage
from shared.cleaner import run_cleaner

get_storage()
run_cleaner()
close_storage()