# Registreert de pixi-omgeving van Meteobase als Jupyter-kernel 'R (Meteobase)'.
#
# De kernel start R via 'pixi run', zodat de omgeving geactiveerd is. Zonder
# activatie staat .pixi/envs/default/Library/bin niet op het PATH; R crasht dan
# op Windows zonder foutmelding bij het laden van pbdZMQ (nodig voor IRkernel).
# Dat gebeurt onder meer als VS Code de kernel start.
#
# Gebruik (vanuit de hoofdmap van de repo):  pixi run install-kernel

kernel_name <- "meteobase"
display_name <- "R (Meteobase)"

# Pad naar pixi.toml; pixi zet PIXI_PROJECT_MANIFEST bij 'pixi run'
manifest <- Sys.getenv("PIXI_PROJECT_MANIFEST", unset = "")
if (manifest == "") {
  manifest <- file.path(getwd(), "pixi.toml")
}
manifest <- normalizePath(manifest, winslash = "\\", mustWork = TRUE)

# Pad naar pixi zelf; een volledig pad voorkomt dat VS Code pixi niet vindt
pixi_exe <- Sys.getenv("PIXI_EXE", unset = "")
if (pixi_exe == "") {
  pixi_exe <- "pixi"
} else {
  pixi_exe <- normalizePath(pixi_exe, winslash = "\\", mustWork = TRUE)
}

# Stap 1: standaard kernelspec laten aanmaken, inclusief de logo's
IRkernel::installspec(user = TRUE, name = kernel_name, displayname = display_name)

# Stap 2: map van de zojuist aangemaakte kernelspec opzoeken
specs <- jsonlite::fromJSON(
  system2("jupyter", c("kernelspec", "list", "--json"), stdout = TRUE)
)
kernel_dir <- specs$kernelspecs[[kernel_name]]$resource_dir
if (is.null(kernel_dir)) {
  stop("Kernelspec '", kernel_name, "' niet gevonden na IRkernel::installspec().")
}

# Stap 3: kernel.json herschrijven, zodat R via 'pixi run' start
spec <- list(
  argv = c(
    pixi_exe, "run", "--manifest-path", manifest,
    "R", "--slave", "-e", "IRkernel::main()", "--args", "{connection_file}"
  ),
  display_name = display_name,
  language = "R"
)
jsonlite::write_json(
  spec,
  file.path(kernel_dir, "kernel.json"),
  auto_unbox = TRUE,
  pretty = TRUE
)

cat("Kernel '", display_name, "' geregistreerd in ", kernel_dir, "\n", sep = "")
cat("Start via: ", pixi_exe, " run --manifest-path ", manifest, "\n", sep = "")
