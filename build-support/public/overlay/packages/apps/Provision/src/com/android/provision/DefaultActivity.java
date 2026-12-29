/*
 * Copyright (C) 2008 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

package com.android.provision;

import android.app.Activity;
import android.app.AppGlobals;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.RemoteException;
import android.os.UserHandle;
import android.provider.Settings;
import android.util.Log;

/**
 * Application that sets the provisioned bit, like SetupWizard does.
 */
public class DefaultActivity extends Activity {

    private static final String TAG = "RocFirstHome";
    private static final ComponentName AT4K = new ComponentName(
            "com.overdevs.at4k", "com.overdevs.at4k.MainActivity");

    @Override
    protected void onCreate(Bundle icicle) {
        super.onCreate(icicle);

        final boolean factoryHome = "roc_os_release_candidate".equals(Build.PRODUCT)
                && UserHandle.myUserId() == UserHandle.USER_SYSTEM
                && Settings.Secure.getInt(getContentResolver(),
                        Settings.Secure.USER_SETUP_COMPLETE, 0) == 0;

        // Add a persistent setting to allow other apps to know the device has been provisioned.
        Settings.Global.putInt(getContentResolver(), Settings.Global.DEVICE_PROVISIONED, 1);
        Settings.Secure.putInt(getContentResolver(), Settings.Secure.USER_SETUP_COMPLETE, 1);

        // remove this activity from the package manager.
        PackageManager pm = getPackageManager();
        ComponentName name = new ComponentName(this, DefaultActivity.class);
        pm.setComponentEnabledSetting(name, PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
                PackageManager.DONT_KILL_APP);

        // The boot-time preferred list can be stale after unlock. Use the same
        // live candidate set as the system HOME picker, with Provision retired,
        // before finishing this activity can cause a new implicit HOME launch.
        if (factoryHome) {
            setFactoryHome(pm);
        }

        // terminate the activity.
        finish();
    }

    private static void setFactoryHome(PackageManager pm) {
        try {
            ActivityInfo target = pm.getActivityInfo(AT4K, 0);
            if (!target.exported || !target.enabled || !target.applicationInfo.enabled
                    || (target.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) == 0) {
                Log.w(TAG, "Bundled launcher unavailable");
                return;
            }
            AppGlobals.getPackageManager().setHomeActivity(AT4K, UserHandle.USER_SYSTEM);
            Intent home = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME);
            if (AT4K.equals(home.resolveActivity(pm))) {
                Log.i(TAG, "Factory HOME resolved");
            } else {
                Log.w(TAG, "Factory HOME pending provisioning");
            }
        } catch (PackageManager.NameNotFoundException | RemoteException | RuntimeException e) {
            // Never strand the device in setup. Keep the ordinary HOME choices
            // and the independent ROC boot receiver available for recovery.
            Log.w(TAG, "Cannot assign factory HOME", e);
        }
    }
}

