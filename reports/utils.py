def write_csv_row(writer, values):
    safe_values = []
    for value in values:
        if isinstance(value, str) and value.lstrip(' \t\r\n')[:1] in {'=', '+', '-', '@'}:
            value = f"'{value}"
        safe_values.append(value)
    writer.writerow(safe_values)
