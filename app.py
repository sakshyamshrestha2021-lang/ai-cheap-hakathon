from flask import Flask, render_template
app = Flask(__name__,static_folder="photos", static_url_path="/photos")
@app.route("/")
def home():
    return render_template("home.html")
@app.route("/cod")
def cod():
    return render_template("COD.html")
@app.route("/cs")
def cs():
    return render_template("cs.html")
@app.route("/freefire")
def freefire():
    return render_template("freefire.html")
@app.route("/pubgi")
def pubgi():
    return render_template("pubgi.html")
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000,debug=True)
