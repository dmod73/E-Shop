using System;
using EShopSimulator.Services;

namespace EShopSimulator
{
    internal class Program
    {
        static void Main(string[] args)
        {
            Console.OutputEncoding = System.Text.Encoding.UTF8;

            var shop = new EShop();
            shop.Start();
        }
    }
}
