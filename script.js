document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("textarea[name^='answer_']").forEach((area) => {
    const counter = document.querySelector(`[data-for="${area.name}"]`);
    const update = () => {
      if (counter) {
        const words = area.value.trim() ? area.value.trim().split(/\s+/).length : 0;
        counter.textContent = `${words} words`;
      }
    };
    area.addEventListener("input", update);
    area.addEventListener("paste", () => {
      window.setTimeout(update, 0);
    });
    update();
  });

  const webcamVideo = document.getElementById("examWebcam");
  const enableWebcam = document.getElementById("enableWebcam");
  const webcamStatus = document.getElementById("webcamStatus");
  const webcamCanvas = document.getElementById("examWebcamCanvas");
  const webcamSnapshot = document.getElementById("webcamSnapshot");
  const examForm = document.getElementById("examForm");
  let webcamStream = null;

  if (enableWebcam && webcamVideo) {
    enableWebcam.addEventListener("click", async () => {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        webcamStatus.textContent = "Webcam access is not supported by this browser.";
        return;
      }
      try {
        webcamStream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 360 } },
          audio: false
        });
        webcamVideo.srcObject = webcamStream;
        webcamStatus.textContent = "Webcam enabled. Your verification snapshot is captured on submission.";
        enableWebcam.textContent = "Webcam enabled";
        enableWebcam.disabled = true;
      } catch (error) {
        webcamStatus.textContent = "Webcam access was denied or unavailable.";
      }
    });

    examForm?.addEventListener("submit", (event) => {
      if (!webcamStream) {
        event.preventDefault();
        webcamStatus.textContent = "Enable the webcam before submitting the exam.";
        document.getElementById("webcamPanel")?.scrollIntoView({ behavior: "smooth" });
        return;
      }
      if (webcamVideo.readyState >= 2) {
        webcamCanvas.width = webcamVideo.videoWidth || 640;
        webcamCanvas.height = webcamVideo.videoHeight || 360;
        webcamCanvas.getContext("2d").drawImage(webcamVideo, 0, 0);
        webcamSnapshot.value = webcamCanvas.toDataURL("image/jpeg", 0.75);
      }
      webcamStream.getTracks().forEach(track => track.stop());
    });
  }
});
