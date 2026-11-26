package com.example.demoapp

import android.content.Context
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager

/** [Torch] backed by the first camera that has a flash unit. */
class CameraTorch(context: Context) : Torch {
    private val cameras = context.getSystemService(CameraManager::class.java)

    override fun set(on: Boolean) {
        val id =
            cameras.cameraIdList.firstOrNull {
                cameras.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true
            } ?: error("No camera with a flash unit")
        cameras.setTorchMode(id, on)
    }
}
