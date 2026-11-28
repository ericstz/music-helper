"""Export the chord model for the Android app and write golden test data.

Outputs:
  app/src/main/assets/chord_cnn.onnx   CNN feature extractor (BN folded in)
  app/src/main/assets/chord_crf.bin    CRF parameters (little-endian float32)
  engine/src/test/resources/golden/... test vectors for the Kotlin engine

The ONNX graph takes the zero-padded log-filtered spectrogram
[1, 1, T+22, 113] and returns per-frame features [1, 128, T, 1]. The
superframe mean is done with an AveragePool, so features[t] matches
chords_ref.chord_features exactly.

Usage:  python -I reference/export_model.py
"""
import struct
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

sys.path.insert(0, str(Path(__file__).parent))
import chords_ref as cr  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "app" / "src" / "main" / "assets"
GOLDEN = ROOT / "engine" / "src" / "test" / "resources" / "golden"
SAMPLE2 = ROOT / "third_party" / "madmom-main" / "tests" / "data" / "audio" / "sample2.wav"


def build_onnx(nn):
    nodes, inits = [], []
    cur, i = "spec", 0
    layers = nn.layers
    k = 0
    while k < len(layers):
        layer = layers[k]
        kind = layer._cls.rsplit(".", 1)[-1]
        if kind == "ConvolutionalLayer":
            bn = layers[k + 1]
            assert bn._cls.endswith("BatchNormLayer")
            # madmom: (Cin, Cout, kh, kw) true convolution  ->  ONNX: (Cout, Cin, kh, kw) correlation
            w = layer.weights.astype(np.float64)[:, :, ::-1, ::-1].transpose(1, 0, 2, 3)
            s = (bn.gamma * bn.inv_std).astype(np.float64)
            w = w * s[:, None, None, None]
            b = bn.beta - (bn.mean - float(layer.bias[0])) * s
            wn, bname = f"w{i}", f"b{i}"
            inits += [numpy_helper.from_array(w.astype(np.float32), wn),
                      numpy_helper.from_array(b.astype(np.float32), bname)]
            nodes.append(helper.make_node("Conv", [cur, wn, bname], [f"c{i}"]))
            nodes.append(helper.make_node("Relu", [f"c{i}"], [f"r{i}"]))
            cur = f"r{i}"
            i += 1
            k += 2
        elif kind == "MaxPoolLayer":
            nodes.append(helper.make_node("MaxPool", [cur], [f"p{i}"], kernel_shape=[1, 2], strides=[1, 2]))
            cur = f"p{i}"
            i += 1
            k += 1
        else:
            raise ValueError(kind)
    # superframes (3 frames) x all 13 bins -> mean
    nodes.append(helper.make_node("AveragePool", [cur], ["features"], kernel_shape=[3, 13], strides=[1, 1]))
    graph = helper.make_graph(
        nodes, "madmom_chords_cnn",
        [helper.make_tensor_value_info("spec", TensorProto.FLOAT, [1, 1, "T_padded", 113])],
        [helper.make_tensor_value_info("features", TensorProto.FLOAT, [1, 128, "T", 1])],
        inits,
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)],
                              producer_name="music_helper")
    model.ir_version = 8
    model.doc_string = ("Port of madmom chords_cnnfeat (Korzeniowski & Widmer 2016). "
                        "Model weights: CC BY-NC-SA 4.0, CPJKU/madmom_models.")
    onnx.checker.check_model(model)
    return model


def write_crf(crf, path):
    with open(path, "wb") as f:
        f.write(b"CRF1")
        f.write(struct.pack("<ii", crf.W.shape[1], crf.W.shape[0]))  # num_states, num_features
        for arr in (crf.pi, crf.tau, crf.c, crf.A, crf.W):
            f.write(np.ascontiguousarray(arr, dtype="<f4").tobytes())


def write_f32(path, arr):
    arr = np.ascontiguousarray(arr, dtype="<f4")
    with open(path, "wb") as f:
        f.write(struct.pack("<i", arr.ndim))
        f.write(struct.pack(f"<{arr.ndim}i", *arr.shape))
        f.write(arr.tobytes())


def main():
    import onnxruntime as ort

    nn, crf = cr.load_models()
    model = build_onnx(nn)
    ASSETS.mkdir(parents=True, exist_ok=True)
    GOLDEN.mkdir(parents=True, exist_ok=True)
    onnx.save(model, ASSETS / "chord_cnn.onnx")
    write_crf(crf, ASSETS / "chord_crf.bin")

    sig = cr.load_audio_44k_int16(SAMPLE2)
    spec = cr.log_filtered_spectrogram(sig)
    feats_ref = cr.chord_features(spec, nn)
    pad = np.zeros((11, spec.shape[1]), dtype=np.float32)
    x = np.vstack([pad, spec, pad])[None, None]
    sess = ort.InferenceSession(str(ASSETS / "chord_cnn.onnx"), providers=["CPUExecutionProvider"])
    feats_onnx = sess.run(None, {"spec": x})[0][0, :, :, 0].T
    err = np.abs(feats_onnx - feats_ref).max()
    print(f"ONNX vs numpy reference: max abs diff {err:.2e}  shape {feats_onnx.shape}")
    assert err < 1e-4, err
    path = cr.crf_viterbi(crf, feats_onnx)
    print("chords:", cr.segments(path))

    # golden data for Kotlin tests
    (GOLDEN / "sample2_mono.pcm16").write_bytes(sig.astype("<i2").tobytes())
    write_f32(GOLDEN / "sample2_spec.f32", spec)
    write_f32(GOLDEN / "sample2_features.f32", feats_ref)
    write_f32(GOLDEN / "filterbank.f32", cr.log_filterbank())
    (GOLDEN / "sample2_path.txt").write_text(" ".join(str(int(c)) for c in path))
    print("wrote", ASSETS, "and", GOLDEN)


if __name__ == "__main__":
    main()
