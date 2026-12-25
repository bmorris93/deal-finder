"""Assemble the page from template.html and the compiled Tailwind stylesheet."""

def render(data, date, cap):
    page = open("template.html").read().replace("/*__CSS__*/", open("styles.css").read())
    # data goes in last, so that nothing inside it is treated as a placeholder
    return page.replace("__DATE__", date).replace("__CAP__", str(cap)).replace("__DATA__", data)
