from .vmck_exporter import VmckExporter

# And add the extension to Krita's list of extensions:
app = Krita.instance()
# Instantiate your class:
extension = VmckExporter(parent = app)
app.addExtension(extension)
