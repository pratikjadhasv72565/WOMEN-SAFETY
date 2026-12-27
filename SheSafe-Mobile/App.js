import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Text, View } from 'react-native';
import { NavigationContainer } from '@react-navigation/native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { StatusBar } from 'expo-status-bar';

import HomeScreen from './src/screens/HomeScreen';
import CheckInScreen from './src/screens/CheckInScreen';
import ContactsScreen from './src/screens/ContactsScreen';
import ReportsScreen from './src/screens/ReportsScreen';
import ResourcesScreen from './src/screens/ResourcesScreen';
import LoginScreen from './src/screens/LoginScreen';
import RegisterScreen from './src/screens/RegisterScreen';

import { api, setUnauthorizedHandler } from './src/services/api';
import {
  clearAuthSession,
  getAuthToken,
  getCachedUser,
  saveAuthSession,
} from './src/services/storage';
import { COLORS } from './src/constants/theme';

const Tab = createBottomTabNavigator();
const Stack = createNativeStackNavigator();

function TabIcon({ route, focused }) {
  const icons = {
    Home: focused ? '🚨' : '🛡️',
    CheckIn: focused ? '⏱️' : '🕐',
    Contacts: focused ? '👥' : '👤',
    Reports: focused ? '📋' : '📝',
    Guides: focused ? '📚' : '📖',
  };
  return <Text style={{ fontSize: 20 }}>{icons[route.name] || '●'}</Text>;
}

function MainTabs({ user, onLogout }) {
  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        headerShown: false,
        tabBarIcon: ({ focused }) => <TabIcon route={route} focused={focused} />,
        tabBarActiveTintColor: COLORS.primary,
        tabBarInactiveTintColor: '#9ca3af',
        tabBarStyle: {
          borderTopWidth: 1,
          borderTopColor: COLORS.border,
          backgroundColor: COLORS.white,
          elevation: 16,
          shadowColor: COLORS.primary,
          shadowOpacity: 0.08,
          shadowRadius: 10,
          paddingBottom: 6,
          paddingTop: 6,
          height: 62,
        },
        tabBarLabelStyle: { fontSize: 11, fontWeight: '700' },
      })}
    >
      <Tab.Screen name="Home" options={{ tabBarLabel: 'SOS' }}>
        {(props) => <HomeScreen {...props} user={user} onLogout={onLogout} />}
      </Tab.Screen>
      <Tab.Screen name="CheckIn" component={CheckInScreen} options={{ tabBarLabel: 'Check-In' }} />
      <Tab.Screen name="Contacts" component={ContactsScreen} options={{ tabBarLabel: 'Guardians' }} />
      <Tab.Screen name="Reports" component={ReportsScreen} options={{ tabBarLabel: 'Reports' }} />
      <Tab.Screen name="Guides" component={ResourcesScreen} options={{ tabBarLabel: 'Guides' }} />
    </Tab.Navigator>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const handleLogout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // Even if offline, clear local secure session immediately
    } finally {
      await clearAuthSession();
      setUser(null);
    }
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(async () => {
      await clearAuthSession();
      setUser(null);
    });

    async function restoreSession() {
      try {
        const token = await getAuthToken();
        if (!token) {
          setUser(null);
          return;
        }
        // Validate stored token with the server before trusting it
        const res = await api.me();
        setUser(res.user);
      } catch (err) {
        if (err && err.status === 401) {
          await clearAuthSession();
          setUser(null);
        } else {
          // Offline or temporary network error: keep cached display user so user can retry or dial 112
          const cached = await getCachedUser();
          setUser(cached);
        }
      } finally {
        setLoading(false);
      }
    }

    restoreSession();
  }, []);

  const handleLogin = useCallback(async (token, userData) => {
    await saveAuthSession(token, userData);
    setUser(userData);
  }, []);

  if (loading) {
    return (
      <View
        style={{
          flex: 1,
          justifyContent: 'center',
          alignItems: 'center',
          backgroundColor: COLORS.primary,
        }}
      >
        <Text style={{ fontSize: 52, marginBottom: 16 }}>🛡️</Text>
        <ActivityIndicator size="large" color={COLORS.white} />
      </View>
    );
  }

  return (
    <NavigationContainer>
      <StatusBar style="dark" />
      {user ? (
        <MainTabs user={user} onLogout={handleLogout} />
      ) : (
        <Stack.Navigator screenOptions={{ headerShown: false }}>
          <Stack.Screen name="Login">
            {(props) => <LoginScreen {...props} onLogin={handleLogin} />}
          </Stack.Screen>
          <Stack.Screen name="Register" component={RegisterScreen} />
        </Stack.Navigator>
      )}
    </NavigationContainer>
  );
}
